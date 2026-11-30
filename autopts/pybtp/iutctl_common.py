#
# auto-pts - The Bluetooth PTS Automation Framework
#
# Copyright (c) 2017, Intel Corporation.
#
# This program is free software; you can redistribute it and/or modify it
# under the terms and conditions of the GNU General Public License,
# version 2, as published by the Free Software Foundation.
#
# This program is distributed in the hope it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License for
# more details.
#

import binascii
import contextlib
import logging
import os
import queue
import re
import threading
import time
from collections.abc import Iterator
from datetime import datetime

import serial

from autopts.pybtp import defs
from autopts.pybtp.parser import HDR_LEN, dec_data, dec_hdr, enc_frame, repr_hdr
from autopts.pybtp.transport import BTPTransport
from autopts.pybtp.types import BTPError
from autopts.utils import get_global_end, raise_on_global_end

log = logging.debug

# BTP communication transport: unix domain socket file name
BTP_ADDRESS = "/tmp/bt-stack-tester"

EVENT_HANDLER = None

# Seconds other threads wait for the response to a BTP command, unless
# the owner reads it with a longer timeout
_CMD_TIMEOUT = 20.0


def set_event_handler(event_handler):
    """This is required by BTPWorker to drive stack"""
    global EVENT_HANDLER

    EVENT_HANDLER = event_handler


@contextlib.contextmanager
def _locked(lock: "threading.Lock | threading.RLock") -> Iterator[None]:
    """Acquire the lock, still reacting to the global end while waiting for it."""
    while not lock.acquire(timeout=0.1):
        raise_on_global_end()

    try:
        yield
    finally:
        lock.release()


class BTPSocket:

    def __init__(self, transport: BTPTransport, log_dir=None, log_file="autopts-iutctl.log"):
        self.transport = transport
        self._rx_buf = bytearray()
        self.log_file = open(os.path.join(log_dir, log_file), "a")
        self.btp_service_id_dict = self.get_svc_id()

    def open(self):
        self._rx_buf.clear()
        self.transport.open()

    def accept(self, timeout=10.0):
        self.transport.accept(timeout)

    @staticmethod
    def get_svc_id():
        """Looks for BTP_SVC_ID variables from the defs.py"""
        btp_service_ids = {}

        for name, value in vars(defs).items():
            if name.startswith('BTP_SERVICE_ID_') and isinstance(value, int):
                trimmed_name = name.replace('BTP_SERVICE_ID_', '')
                btp_service_ids[trimmed_name] = value

        return btp_service_ids

    def write_to_log(self, req, data, hex_data):
        """Log decoded header and raw data"""
        current_time = datetime.now().strftime('%H:%M:%S:%f')
        f = self.log_file
        indent = ' ' * 18

        hex_data = hex_data[:14] + "|" + hex_data[14 + 1:]

        if len(hex_data) > 47:
            # This ensures clean text indentation for longer raw data, with 16 bytes per line
            hex_data = '\n' + indent + re.sub(r'(.{48})', r'\1\n' + indent, hex_data)

        if req:
            f.write(f'{current_time[:-3]}    > {self.parse_data(data)} {hex_data}\n')
        else:
            f.write(f'{current_time[:-3]}    < {self.parse_data(data)} {hex_data}\n')

    def write_err_status(self, data, hex_data, status):
        """Log command status value for error response"""
        current_time = datetime.now().strftime('%H:%M:%S:%f')
        f = self.log_file
        status_values = {
            1: 'Fail',
            2: 'Unknown Command',
            3: 'Not Ready',
            4: 'Invalid Index'
        }
        err_status = status_values[int(status)]
        f.write(f'{current_time[:-3]}    < {self.parse_data(data, err_status)} {hex_data}\n')

    def _fill_rx_buf(self, size, timeout):
        while len(self._rx_buf) < size:
            chunk = self.transport.recv(size - len(self._rx_buf), timeout)
            logging.debug("Read %d bytes", len(chunk))
            self._rx_buf += chunk

    def read(self, timeout=20.0):
        """Read BTP data from socket

        timeout - read timeout in seconds"""
        try:
            self._fill_rx_buf(HDR_LEN, timeout)
            hdr = self._rx_buf[:HDR_LEN]
            tuple_hdr = dec_hdr(hdr)
            frame_len = HDR_LEN + tuple_hdr.data_len

            self._fill_rx_buf(frame_len, timeout)
        except TimeoutError:
            # BTP has no frame delimiter, so resync on silence
            if self._rx_buf:
                logging.warning("Dropped incomplete BTP frame: %s", self._rx_buf.hex(' '))
                self._rx_buf.clear()
            raise

        data = self._rx_buf[HDR_LEN:frame_len]
        del self._rx_buf[:frame_len]

        hex_hdr = ' '.join(hdr.hex()[i:i + 2] for i in range(0, len(hdr.hex()), 2))
        logging.debug("Received: hdr: %s %r", repr_hdr(tuple_hdr), hdr)

        data_string = binascii.hexlify(data).decode('utf-8')
        data_string = ' '.join(f'{data_string[i:i + 2]}' for i in range(0, len(data_string), 2))
        raw_data = hex_hdr if data_string == '' else hex_hdr + ' ' + data_string

        if tuple_hdr.op == 0:
            self.write_err_status(tuple_hdr, raw_data, data_string)
        else:
            # 0 for logging response, 1 for command
            self.write_to_log(0, tuple_hdr, raw_data)
        log(f"Received data: { {data_string} }, {data}")

        return tuple_hdr, dec_data(data)

    def send(self, svc_id, op, ctrl_index, data):
        """Send BTP formated data over socket"""
        logging.debug("%r %r %r %r",
                      svc_id, op, ctrl_index, str(data))

        frame = enc_frame(svc_id, op, ctrl_index, data)

        logging.debug("sending frame %r", frame.hex())

        hex_data = ' '.join(frame.hex()[i:i + 2] for i in range(0, len(frame.hex()), 2))
        tuple_data = (svc_id, op, ctrl_index, len(data) if isinstance(data, (str, bytearray)) else data)
        # 0 for logging response, 1 for command
        self.write_to_log(1, tuple_data, hex_data)
        self.transport.send(frame)

    def parse_data(self, data, extra=None):
        def get_btp_cmd_name(prefix, op_code):
            """Looks for BTP Command variables from the defs.py"""
            if op_code in ('0x0', '0x00'):
                return 'BTP_ERROR'
            for key, value in vars(defs).items():
                if (key.startswith(f'BTP_{prefix}_CMD_') and value == int(op_code, 16)) or\
                        (key.startswith(f'BTP_{prefix}_EV_') and value == int(op_code, 16)):
                    return key

            return 'BTP Undecoded'  # Return if no matching variable is found

        parsed_data = ''
        svc_name = ''
        if isinstance(data, str):
            svc_id = data[:2]
            opc = data[2:4]
        else:
            svc_id, opc, ctrl_idx, data_len = data[0], data[1], data[2], data[3]
        for name, btp_id in self.btp_service_id_dict.items():
            if btp_id == int(svc_id):
                svc_name += name
                break

        indent = "\n" + (" " * 17)

        def to_hex(x):
            return f"0x{int(x):02x}"
        btp_command = get_btp_cmd_name(svc_name, to_hex(opc))
        parsed_data += f'{btp_command} ({to_hex(svc_id)}|{to_hex(opc)}|{to_hex(ctrl_idx)})'
        if extra:
            parsed_data += f' {extra}'
        parsed_data += f'{indent} raw data ({data_len}):'

        return parsed_data

    def close(self):
        try:
            self.transport.close()
        except OSError as e:
            logging.exception(e)
        self.log_file.close()
        self.log_file = None


class BTPWorker:
    def __init__(self, sock, iut_name=None):
        super().__init__()

        self._socket = sock
        self._iut_name = iut_name
        self._rx_queue = queue.Queue()
        self._running = threading.Event()
        self._closed = threading.Event()
        self._lock = threading.Lock()
        # The IUT handles one BTP command at a time, so a command is sent
        # only after the response to the previous one has been read.
        self._cmd_lock = threading.RLock()
        # Set when the command slot may have become free.
        self._cmd_released = threading.Event()
        # Thread that holds the command slot, None if free.
        # A thread object, as an ident may be reused by a new thread.
        self._cmd_owner: threading.Thread | None = None
        # (Service ID, opcode) of the command awaiting the response
        self._cmd_pending: tuple[int, int] | None = None
        # Monotonic time after which other threads stop waiting for the response
        self._cmd_deadline: float = 0.0
        # Threads waiting to send, in arrival order
        self._cmd_waiters: list[threading.Thread] = []

        self._rx_worker = threading.Thread(target=self._rx_task)
        self._rx_worker.name = f'BTPWorker{self._rx_worker.name}'

        self.event_handler_cb = None

    def _rx_task(self):
        log(f'{threading.current_thread().name} started')

        if self._iut_name is not None:
            from autopts.pybtp.btp import get_iut_method as get_iut
            iutctl = get_iut()
            if hasattr(iutctl, 'select_iut'):
                # Select which IUT instance will be used by this thread
                iutctl.select_iut(iut_name=self._iut_name)

        socket_ok = True
        while self._running.is_set() and not get_global_end():
            try:
                data = self._socket.read(timeout=1.0)
                self._closed.clear()

                hdr = data[0]
                if hdr.op >= 0x80:
                    # Do not put handled events on RX queue
                    ret = EVENT_HANDLER(*data)
                    if ret is True:
                        continue

                self._rx_queue.put(data)
                socket_ok = True
            except TimeoutError:
                # No data, but no transport error either, so the connection
                # is up, e.g. again after a transient serial error
                self._closed.clear()
            except OSError:
                if socket_ok:
                    socket_ok = False
                    log("socket.error: BTPSocket is closed")
                # E.g. the IUT has closed the connection. Fail the awaited
                # response and do not retry in a busy loop.
                self._closed.set()
                time.sleep(1)
            except Exception as e:
                logging.error("%r", e)

        log(f'{threading.current_thread().name} finishing...')

    def read(self, timeout=20.0):
        try:
            with _locked(self._cmd_lock):
                if self._cmd_owner is threading.current_thread():
                    # Other threads wait as long as this thread does
                    self._cmd_deadline = max(self._cmd_deadline, time.monotonic() + timeout)

            data = self._read(timeout)

            hdr = data[0]
            with _locked(self._cmd_lock):
                # Release only on the response or error status to the pending command
                if self._cmd_pending is not None and hdr.svc_id == self._cmd_pending[0] and \
                        hdr.op in (self._cmd_pending[1], defs.BTP_STATUS):
                    self._release_cmd()
        except BaseException:
            # Let other threads send
            self._release_cmd()
            raise

        return data

    def _read(self, timeout):
        logging.debug("")

        deadline = time.monotonic() + timeout

        while True:
            raise_on_global_end()

            if self._closed.is_set() and self._rx_queue.empty():
                raise ConnectionError("BTP connection closed")

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError

            try:
                # Wake up from time to time to check the conditions above
                data = self._rx_queue.get(timeout=min(remaining, 0.1))
            except queue.Empty:
                continue

            self._rx_queue.task_done()

            return data

    def _acquire_cmd(self) -> None:
        """Wait until no other thread awaits a response to its BTP command.

        After the owner's deadline the next command is sent anyway, so
        a missing read of a response does not block other threads forever.
        """
        current_thread = threading.current_thread()
        if current_thread is self._rx_worker:
            # The response could not be received while this thread waits
            logging.error("BTP command sent from an event handler")
            return

        try:
            with _locked(self._cmd_lock):
                self._raise_on_closed()

                if self._cmd_owner is current_thread:
                    self._cmd_deadline = time.monotonic() + _CMD_TIMEOUT
                    return

                # First come, first served, so a thread sending many
                # commands in a row does not starve the others
                self._cmd_waiters.append(current_thread)

            while True:
                with _locked(self._cmd_lock):
                    self._raise_on_closed()

                    if self._cmd_owner is not None and not self._cmd_owner.is_alive():
                        # The owner ended without reading the response
                        self._cmd_owner = None
                        self._cmd_pending = None

                    # A waiter could end without removing itself
                    self._cmd_waiters[:] = [t for t in self._cmd_waiters if t.is_alive()]

                    take = False
                    if self._cmd_waiters[0] is current_thread:
                        if self._cmd_owner is None:
                            take = True
                        elif time.monotonic() >= self._cmd_deadline:
                            logging.error("No read of the response to BTP command %r sent by %s, "
                                          "sending the next one", self._cmd_pending, self._cmd_owner.name)
                            take = True

                    if take:
                        self._cmd_waiters.remove(current_thread)
                        self._cmd_owner = current_thread
                        self._cmd_pending = None
                        self._cmd_deadline = time.monotonic() + _CMD_TIMEOUT
                        return

                    self._cmd_released.clear()

                raise_on_global_end()

                # Wake up on a release, or poll the conditions above
                self._cmd_released.wait(0.1)
        finally:
            with _locked(self._cmd_lock):
                if current_thread in self._cmd_waiters:
                    self._cmd_waiters.remove(current_thread)

                # The next waiter may be first now
                self._cmd_released.set()

    def _raise_on_closed(self) -> None:
        """Raise ConnectionError if the connection is closed, as no command can be sent."""
        # A read in progress during close() may clear _closed again
        if self._closed.is_set() or not self._running.is_set():
            raise ConnectionError("BTP connection closed")

    def _release_cmd(self) -> None:
        """Let other threads send their BTP commands, if this thread awaited a response."""
        with _locked(self._cmd_lock):
            if self._cmd_owner is threading.current_thread():
                self._cmd_owner = None
                self._cmd_pending = None
                self._cmd_released.set()

    def _send_cmd(self, svc_id: int, op: int, ctrl_index: int, data: bytes | bytearray | str | int) -> None:
        """Send a BTP command, recording it as awaiting the response of this thread."""
        with _locked(self._cmd_lock):
            # close() may have run while this thread waited for _lock
            self._raise_on_closed()

            if self._cmd_owner is threading.current_thread():
                self._cmd_pending = (svc_id, op)

        self._socket.send(svc_id, op, ctrl_index, data)

    def send(self, svc_id, op, ctrl_index, data):
        try:
            self._acquire_cmd()
            with _locked(self._lock):
                self._send_cmd(svc_id, op, ctrl_index, data)
        except BaseException:
            # The response will not come
            self._release_cmd()
            raise

    def send_wait_rsp(self, svc_id, op, ctrl_index, data):
        try:
            self._acquire_cmd()
            with _locked(self._lock):
                self._send_cmd(svc_id, op, ctrl_index, data)
                deadline = time.monotonic() + _CMD_TIMEOUT
                while True:
                    tuple_hdr, tuple_data = self.read(max(deadline - time.monotonic(), 0.0))
                    if tuple_hdr.op < 0x80:
                        break

                    # Not the response, which is still to come
                    logging.warning("Unhandled BTP event (0x%02x|0x%02x) read instead of the response, skipped",
                                    tuple_hdr.svc_id, tuple_hdr.op)
        finally:
            # Done with the response, also if it does not match or the
            # command was not sent
            self._release_cmd()

        if tuple_hdr.svc_id != svc_id:
            raise BTPError(
                f"Incorrect service ID {tuple_hdr.svc_id} in the response, expected {svc_id}!"
            )

        if tuple_hdr.op == defs.BTP_STATUS:
            raise BTPError("Error opcode in response!")

        if op != tuple_hdr.op:
            raise BTPError(
                f"Invalid opcode 0x{tuple_hdr.op:02x} in the response, expected 0x{op:02x}!"
            )

        return tuple_data

    def _reset_rx_queue(self):
        while not self._rx_queue.empty():
            try:
                self._rx_queue.get_nowait()
            except queue.Empty:
                continue

            self._rx_queue.task_done()

    def accept(self, timeout=10.0):
        logging.debug("")

        self._socket.accept(timeout)

        self._running.set()
        self._rx_worker.start()

    def close(self):
        if self._running.is_set():
            self._running.clear()

            # is_alive returns True if a thread has not been started
            # and may result in deadlock here.
            while self._rx_worker.is_alive() and not get_global_end():
                log('Waiting for _rx_worker to finish ...')
                self._rx_worker.join(timeout=1)

        self._reset_rx_queue()

        try:
            # Fail commands sent from now on, and do not let other threads
            # wait for a response that will not come
            with _locked(self._cmd_lock):
                self._closed.set()
                self._cmd_owner = None
                self._cmd_pending = None
                self._cmd_released.set()
        finally:
            # Also on the global end
            self._socket.close()

    def register_event_handler(self, event_handler):
        self.event_handler_cb = event_handler


class LoggerWorker:

    def __init__(self, com, baud, log_dir):
        self._running = threading.Event()
        self._rx_worker = threading.Thread(target=self._rx_task)
        self._rx_worker.name = f'LoggerWorker{self._rx_worker.name}'
        self._log_file = open(os.path.join(log_dir, "autopts-iutctl_net.log"), "a")
        self._ser = serial.Serial(port=com, baudrate=baud, timeout=1)

    def _rx_task(self):
        log(f'{threading.current_thread().name} started')
        while self._running.is_set() and not get_global_end():
            try:
                data = self._ser.read(99999)
            except serial.SerialException:
                continue
            text = data.decode('utf-8', errors='replace')
            self._log_file.write(text)

        log(f'{threading.current_thread().name} finishing...')

    def start(self):
        self._running.set()
        self._rx_worker.start()

    def close(self):
        if self._running.is_set():
            self._running.clear()

            # is_alive returns True if a thread has not been started
            # and may result in deadlock here.
            while self._rx_worker.is_alive() and not get_global_end():
                log('Waiting for _rx_worker to finish ...')
                self._rx_worker.join(timeout=1)

        if self._ser:
            self._ser.close()

        if self._log_file:
            self._log_file.close()
