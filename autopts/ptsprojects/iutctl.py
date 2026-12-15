#
# auto-pts - The Bluetooth PTS Automation Framework
#
# Copyright (c) 2017, Intel Corporation.
# Copyright (c) 2025, Atmosic.
# Copyright (c) 2025, Codecoup.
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

import logging
import os
import sys
import time
from contextvars import ContextVar

import serial

from autopts.config import FILE_PATHS, IUTMode
from autopts.ptsprojects.boards import Board, tty_to_com
from autopts.ptsprojects.stack import Stack
from autopts.pybtp import btp, defs
from autopts.pybtp.iutctl_common import BTP_ADDRESS, BTPSocket, BTPWorker, LoggerWorker
from autopts.pybtp.transport import SerialTransport, SocketServerTransport
from autopts.pybtp.types import BTPInitError, EventTimeoutError
from autopts.rtt import BTMON, RTTLogger
from autopts.utils import get_global_end

log = logging.debug


def get_qemu_cmd(kernel_image, qemu_bin, btp_address=BTP_ADDRESS, qemu_options="", **kwargs):
    """Returns a command to QEMU

    kernel_image -- Path to kernel image"""

    qemu_cmd = (
        f"{qemu_bin} -nographic "
        f"-serial mon:stdio "
        f"-serial unix:{btp_address} "
        f"-serial unix:/tmp/bt-server-bredr "
        f"-kernel {kernel_image} "
        f"{qemu_options}"
    )

    return qemu_cmd


def get_native_cmd(kernel_image, hci, tty_baudrate, btp_address, rtscts, **kwargs):
    """Return native command"""

    flow_control = "crtscts" if rtscts else ""

    # Controllers without a public address get a static random one from the native_sim entropy.
    # Seed it per HCI device, otherwise IUTs started at the same time get the same identity.
    # 0x5678 is the default native_sim seed.
    return (
        f"{kernel_image} --bt-dev=hci{hci} --seed={0x5678 + int(hci)} "
        f'--attach_uart_cmd="socat %s,rawer,b{tty_baudrate},{flow_control} UNIX-CONNECT:{btp_address} &"'
    )


def get_btattach_cmd(btattach_bin, tty, tty_baudrate, **kwargs):
    return f"{btattach_bin} -B {tty} -S {tty_baudrate} -P h4"


def get_btproxy_cmd(btproxy_bin, hci, **kwargs):
    return f"{btproxy_bin} -u -i {hci} -z"


class IutCtl:
    """Generic IUT Control Class"""

    def __init__(self, args):
        """Constructor."""
        log(f"{self.__class__}.{self.__init__.__name__} kernel_image={args.kernel_image} "
            f"tty_file={args.tty_file} board_name={args.board_name}")

        self.iut_target_name = args.iut_target_name
        self.iut_mode = args.iut_mode
        self.pylink_reset = args.pylink_reset
        self.device_core = args.device_core
        self.rtt_search_range = args.rtt_search_range
        self.debugger_snr = args.debugger_snr
        self.kernel_image = args.kernel_image
        self.kernel_cpu = args.kernel_cpu
        self.tty_file = args.tty_file
        self._net_tty_file = args.net_tty_file
        self.tty_baudrate = args.tty_baudrate
        self.btattach_bin = args.btattach_bin
        self._btattach_at_every_test_case = args.btattach_at_every_test_case
        self.btproxy_bin = args.btproxy_bin
        self.qemu_bin = args.qemu_bin
        self.qemu_options = args.qemu_options
        self.btmgmt_bin = args.btmgmt_bin
        self.hid_vid = args.hid_vid
        self.hid_pid = args.hid_pid
        self.hid_serial = args.hid_serial
        self.hci = args.hci
        self.gdb = args.gdb
        self.is_running = False
        self.board = None
        self.btp_address = BTP_ADDRESS
        self.socket_srv = None
        self.btp_socket = None
        self.test_case = None
        self._rtt_logger = None
        self._rtt_logger_name = 'Logger'
        self._btmon_rtt_name = 'btmonitor'
        self._btmon = None
        # Seconds the RTT logs and btmon are still collected after the test case
        self._rtt_log_syncto: float = getattr(args, 'rtt_log_syncto', 0)
        self._btattach = None
        self._btproxy = None
        self._uart_logger = None
        self._qemu = None
        self._native = None
        self.rtscts = args.rtscts
        self._start_mode = None
        self._stop_mode = None
        self.get_btproxy_cmd = get_btproxy_cmd
        self.get_qemu_cmd = get_qemu_cmd
        self.get_btattach_cmd = get_btattach_cmd
        self.get_native_cmd = get_native_cmd
        self.boot_log = ''

        if args.board_name:
            self.board = Board(args.board_name, self)
            if not self.rtt_search_range:
                self.rtt_search_range = self.board.rtt_search_range

            if self.debugger_snr:
                self.btp_address = BTP_ADDRESS + self.debugger_snr
                self._rtt_logger = RTTLogger() if args.rtt_log else None
        self._btmon = BTMON() if args.btmon else None

        if self.iut_mode == IUTMode.TTY:
            self._start_mode = self._start_tty_mode
            self._stop_mode = self._stop_tty_mode

        elif self.iut_mode == IUTMode.QEMU:
            from autopts.ptsprojects.utils.btattach import Btattach
            from autopts.ptsprojects.utils.btproxy import Btproxy
            from autopts.ptsprojects.utils.qemu import QEMU
            self._qemu = QEMU()
            self._start_mode = self._start_qemu_mode
            self._stop_mode = self._stop_qemu_mode
            self._btproxy = Btproxy() if self.btproxy_bin else None
            self._btattach = Btattach(self.btmgmt_bin) if self.btattach_bin else None

            if not self._btattach_at_every_test_case:
                self.btattach_start()
        elif self.iut_mode == IUTMode.NATIVE:
            from autopts.ptsprojects.utils.btattach import Btattach
            from autopts.ptsprojects.utils.native import NativeIUT
            self._native = NativeIUT()
            self._start_mode = self._start_native_mode
            self._stop_mode = self._stop_native_mode
            self._btattach = Btattach(self.btmgmt_bin) if self.btattach_bin else None

            if not self._btattach_at_every_test_case:
                self.btattach_start()
        else:
            raise Exception(f"Mode {self.iut_mode} is not supported.")

        self.stack = Stack()
        self.stack.synch_init()

    def start(self, test_case):
        """Starts the IUT"""

        log(f"{self.__class__}.{self.start.__name__}")

        self.is_running = True
        self.test_case = test_case

        self._start_mode(test_case)

    def btattach_start(self, log_dir=FILE_PATHS['TMP_DIR']):
        if self._btattach is None:
            return

        log(f"{self.__class__}.{self.btattach_start.__name__}")

        self.flush_serial(self.rtscts)
        btattach_cmd = self.get_btattach_cmd(btattach_bin=self.btattach_bin,
                                             tty=self.tty_file,
                                             tty_baudrate=self.tty_baudrate)
        self.hci = self._btattach.start(btattach_cmd, log_dir=log_dir)

        if self.btmgmt_bin:
            from autopts.ptsprojects.utils.btproxy import btmgmt_power_off_hci
            btmgmt_power_off_hci(self.btmgmt_bin, self.hci)

    def btattach_stop(self):
        if self._btattach is None:
            return

        log(f"{self.__class__}.{self.btattach_stop.__name__}")

        self._btattach.close()
        if self.board:
            self.board.reset()

    def _start_tty_mode(self, test_case):
        do_reset = not self.gdb

        if do_reset and len(self.stack.core.event_queues[defs.BTP_CORE_EV_IUT_READY]) == 0:
            # For HW, the IUT ready event is triggered at its reset.
            # Since the board.reset() is called at the end of each
            # test case, to avoid double reset let's use board.reset()
            # only if it was not received, e.g. at the beginning of
            # the first test case.
            self.board.reset()

        # If the board has been reset before BTP socket is open, it is possible
        # to receive none, a partial or whole IUT ready event.
        # SerialTransport drops it on open.
        tty = tty_to_com(self.tty_file) if sys.platform == "win32" else self.tty_file
        transport = SerialTransport(tty, self.tty_baudrate, self.rtscts)
        self.socket_srv = BTPSocket(transport, test_case.log_dir, f"autopts-iutctl-{self.iut_target_name}.log")
        self.socket_srv.open()
        self.btp_socket = BTPWorker(self.socket_srv, iut_name=self.iut_target_name)
        self.btp_socket.accept()

        if do_reset and len(self.stack.core.event_queues[defs.BTP_CORE_EV_IUT_READY]) == 0:
            # Reset the board here to capture the IUT Ready event at
            # the beginning of the first test case.
            self.board.reset()

    def _start_qemu_mode(self, test_case):
        self.socket_srv = BTPSocket(SocketServerTransport(self.btp_address), test_case.log_dir,
                                    f"autopts-iutctl-{self.iut_target_name}.log")
        self.socket_srv.open()
        self.btp_socket = BTPWorker(self.socket_srv, iut_name=self.iut_target_name)

        if self._btattach and self._btattach_at_every_test_case:
            self.btattach_start(test_case.log_dir)

        if self._btproxy:
            if self.hid_serial:
                from autopts.ptsprojects.utils.btproxy import find_hci_device
                self.hci = find_hci_device(self.hid_vid, self.hid_pid, self.hid_serial)
                if self.hci is None:
                    raise Exception(f"Could not find the device: VID={self.hid_vid} "
                                    f"PID={self.hid_pid} SN={self.hid_serial}")

            btproxy_cmd = self.get_btproxy_cmd(btproxy_bin=self.btproxy_bin,
                                               hci=self.hci)
            self._btproxy.start(btproxy_cmd, self.hci, test_case.log_dir, self.btmgmt_bin)

        qemu_cmd = self.get_qemu_cmd(kernel_image=self.kernel_image,
                                     qemu_bin=self.qemu_bin,
                                     btp_address=self.btp_address,
                                     qemu_options=self.qemu_options)

        log(f"Starting QEMU process: {qemu_cmd}")

        self._qemu.start(qemu_cmd, self.boot_log, test_case.log_dir)

        self.btp_socket.accept()

    def _start_native_mode(self, test_case):
        self.socket_srv = BTPSocket(SocketServerTransport(self.btp_address), test_case.log_dir,
                                    f"autopts-iutctl-{self.iut_target_name}.log")
        self.socket_srv.open()
        self.btp_socket = BTPWorker(self.socket_srv, iut_name=self.iut_target_name)

        if self._btattach and self._btattach_at_every_test_case:
            self.btattach_start(test_case.log_dir)
        elif self.hid_serial:
            from autopts.ptsprojects.utils.btproxy import find_hci_device
            self.hci = find_hci_device(self.hid_vid, self.hid_pid, self.hid_serial)
            if self.hci is None:
                raise Exception(f"Could not find the device: VID={self.hid_vid} "
                                f"PID={self.hid_pid} SN={self.hid_serial}")

        if self._btmon:
            self.btmon_start()

        native_cmd = self.get_native_cmd(kernel_image=self.kernel_image,
                                         hci=self.hci,
                                         tty_baudrate=self.tty_baudrate,
                                         btp_address=self.btp_address,
                                         rtscts=self.rtscts)

        log(f"Starting native process: {native_cmd}")

        self._native.start(native_cmd, test_case.log_dir)

        self.btp_socket.accept()

    def flush_serial(self, rtscts=False):
        log("%s.%s", self.__class__, self.flush_serial.__name__)
        # Try to read data or timeout
        try:
            if sys.platform == 'win32':
                tty = tty_to_com(self.tty_file)
            else:
                tty = self.tty_file

            ser = serial.Serial(port=tty,
                                baudrate=self.tty_baudrate,
                                rtscts=rtscts,
                                timeout=1)
            ser.read(99999)
            ser.close()
        except serial.SerialException:
            pass

    def btmon_start(self):
        if self._btmon:
            log_file = os.path.join(self.test_case.log_dir,
                                    self.test_case.name.replace('/', '_') +
                                    f'_{self.iut_target_name}_btmon.log')
            self._btmon.start(self._btmon_rtt_name, log_file, self.device_core, self.debugger_snr, self.hci,
                              self.rtt_search_range)

    def btmon_stop(self):
        if self._btmon:
            self._btmon.stop()

    def rtt_logger_start(self):
        if self._rtt_logger:
            log_file = os.path.join(self.test_case.log_dir,
                                    self.test_case.name.replace('/', '_') +
                                    f'_{self.iut_target_name}_iutctl.log')
            self._rtt_logger.start(self._rtt_logger_name, log_file, self.device_core,
                                   self.debugger_snr, self.rtt_search_range)

    def rtt_logger_stop(self):
        if self._rtt_logger:
            self._rtt_logger.stop()

    def wait_iut_ready_event(self, reset=True):
        """Wait until IUT sends ready event after power up"""
        if self.gdb:
            return

        if reset:
            # Some test cases require the IUT to be reset during the test.
            if self.iut_mode == IUTMode.TTY:
                # For HW, the IUT ready event is triggered at board.reset().
                # There is no need to reopen the BTP socket.
                self.stack.core.event_queues[defs.BTP_CORE_EV_IUT_READY].clear()
                self.board.reset()
            else:
                # For QEMU, the IUT ready event is sent at startup of the process.
                self.stop()
                self.start(self.test_case)

        try:
            ev = self.stack.core.wait_iut_ready_ev(30)
        except EventTimeoutError:
            ev = None
        # Clear, because if the board has reset unexpectedly in the middle
        # of a test case, two IUT events may be received because of cleanup.
        self.stack.core.event_queues[defs.BTP_CORE_EV_IUT_READY].clear()
        if not ev:
            self.stop()
            raise BTPInitError('IUT ready event NOT received!')

        log("IUT ready event received OK")

        if not reset:
            # Final steps of IUT startup. The IUT is ready, let's open the loggers.

            if self._net_tty_file:
                self._uart_logger = LoggerWorker(self._net_tty_file, self.tty_baudrate,
                                                 self.test_case.log_dir)
                self._uart_logger.start()

            if not self.iut_mode == IUTMode.NATIVE:
                # For native mode btmon has been already started
                self.rtt_logger_start()
                self.btmon_start()

    def get_supported_svcs(self):
        btp.read_supp_svcs()

    def stop(self):
        """Powers off the IUT"""
        log("%s.%s", self.__class__, self.stop.__name__)

        if not self.is_running:
            return

        self._stop_mode()

        self.is_running = False

    def check_alive(self) -> None:
        """Raises IUTExitedError if the process of the running IUT has ended."""
        if not self.is_running:
            return

        for process in (self._native, self._qemu):
            if process:
                process.check_alive()

    def _stop_tty_mode(self):
        if (self._rtt_logger or self._btmon) and self._rtt_log_syncto > 0:
            time.sleep(self._rtt_log_syncto)

        # Let both of them read their remaining data at the same time
        if self._rtt_logger:
            self._rtt_logger.request_stop()
        if self._btmon:
            self._btmon.request_stop()

        self.rtt_logger_stop()
        self.btmon_stop()

        if not self.gdb and self.stack.core and not get_global_end():

            self.stack.core.event_queues[defs.BTP_CORE_EV_IUT_READY].clear()
            self.board.reset()

            # We have to wait for IUT ready event before we close socket
            try:
                ev = self.stack.core.wait_iut_ready_ev(30, False)
            except EventTimeoutError:
                ev = None
            if ev:
                log("IUT ready event received OK")
            else:
                log('IUT ready event NOT received!')

        if self.btp_socket:
            self.btp_socket.close()
            self.btp_socket = None

        if self._net_tty_file:
            self._uart_logger.close()

    def _stop_qemu_mode(self):
        if self.btp_socket:
            self.btp_socket.close()
            self.btp_socket = None

        if self._btattach and self._btattach_at_every_test_case:
            self.btattach_stop()

        if self._qemu:
            self._qemu.close()

        if self._btproxy:
            self._btproxy.close()

    def _stop_native_mode(self):
        if self.btp_socket:
            # Ignore any errors eg. if GAP was not registered or already powered down
            try:
                btp.gap.gap_set_powered_off()
            except Exception as e:
                log(f'gap_set_powered_off failed {e}')
                pass

            self.btp_socket.close()
            self.btp_socket = None

        if self._btattach and self._btattach_at_every_test_case:
            self.btattach_stop()

        if self._native:
            self._native.close()

        if self._btmon:
            self.btmon_stop()

    def get_stack(self):
        return self.stack

    def cleanup_stack(self):
        self.stack.cleanup()


class IutCtlWrapper:
    def __init__(self, args):
        object.__setattr__(self, '_iut_targets', None)
        object.__setattr__(self, '_active_iut_target', None)
        object.__setattr__(self, '_active_iut_target_name', None)
        object.__setattr__(self, '_iut_map', {'0': 'iut0', '1': 'iut1'})

        self._iut_targets = {}

        for target_name in args.iut_targets_args:
            iutctl = IutCtl(args.iut_targets_args[target_name])
            self._iut_targets[target_name] = iutctl

        iut_target_name = next(iter(self._iut_targets))
        self._active_iut_target = ContextVar("active_iut_target")
        self._active_iut_target.set(self._iut_targets[iut_target_name])
        self._active_iut_target_name = ContextVar("active_iut_target_name")
        self._active_iut_target_name.set(iut_target_name)

    def select_iut(self, iut_id=None, iut_name=None):
        """
        Select which IUT instance will be used by the calling thread.
        This is a part of a workaround that allows threads to receive
        a right IUT instance (and its stack) from get_iut() and get_stack().
        """
        if iut_id is not None:
            name = self._iut_map[str(iut_id)]
        else:
            name = iut_name
        self._active_iut_target.set(self._iut_targets[name])
        self._active_iut_target_name.set(name)
        log(f"Selected IUT controller: {iut_id}->{name}")

    def set_iut_map(self, iut_map):
        log(f"IUT updated: {iut_map}")
        self._iut_map = {}
        for iut_id in iut_map:
            self._iut_map[str(iut_id)] = iut_map[iut_id]

    def get_iut_map(self):
        return self._iut_map

    def check_alive(self) -> None:
        """Raises IUTExitedError if the process of a running IUT has ended."""
        for iutctl in self._iut_targets.values():
            iutctl.check_alive()

    def __getattribute__(self, name):
        try:
            return object.__getattribute__(self, name)
        except AttributeError:
            return getattr(self._active_iut_target.get(), name)

    def __setattr__(self, name, value):
        target = object.__getattribute__(self, '_active_iut_target')

        if target and hasattr(target.get(), name):
            setattr(target.get(), name, value)
        else:
            object.__setattr__(self, name, value)
