#
# auto-pts - The Bluetooth PTS Automation Framework
#
# Copyright (c) 2017, Intel Corporation.
# Copyright (c) 2024, Codecoup.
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
import inspect
import logging
from threading import Event, Lock, Timer
from time import sleep

from autopts.utils import raise_on_global_end


class Property:
    def __init__(self, data):
        self._lock = Lock()
        self.data = data

    def __get__(self, instance, owner):
        with self._lock:
            return getattr(instance, self.data)

    def __set__(self, instance, value):
        with self._lock:
            setattr(instance, self.data, value)


class WildCard:
    def __eq__(self, other):
        return True


def timeout_cb(timeout, flag, condition):
    logging.error(
        f"Timeout after {timeout} seconds while waiting for event {flag} "
        f"with condition {inspect.getsource(condition)}"
    )
    flag.clear()


def check_iut_alive() -> None:
    """Raises IUTExitedError if the process of a running IUT has ended."""
    # Imported here, as btp imports the stack
    from autopts.pybtp.btp import get_iut_method

    iut = get_iut_method()
    if hasattr(iut, 'check_alive'):
        iut.check_alive()


def wait_for_event(timeout, test, *args, **kwargs):
    if test(*args, **kwargs):
        return True

    flag = Event()
    flag.set()

    t = Timer(timeout, timeout_cb, [timeout, flag, test])
    t.name = f'EventTimer{t.name}'
    t.start()

    try:
        while flag.is_set():
            raise_on_global_end()
            check_iut_alive()

            result = test(*args, **kwargs)
            if result:
                return result

            sleep(0.1)
    finally:
        t.cancel()

    return False


def wait_event_with_condition(event_queue, condition_cb, timeout, remove):
    flag = Event()
    flag.set()

    t = Timer(timeout, timeout_cb, [timeout, flag, condition_cb])
    t.start()

    try:
        while flag.is_set():
            raise_on_global_end()
            check_iut_alive()

            for ev in event_queue:
                if isinstance(ev, tuple):
                    result = condition_cb(*ev)
                else:
                    result = condition_cb(ev)

                if result:
                    if ev and remove:
                        event_queue.remove(ev)

                    return ev

            # TODO: Use wait() and notify() from threading.Condition
            #  instead of sleep()
            sleep(0.1)
    finally:
        t.cancel()

    return None
