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
from collections.abc import Callable, Iterable
from threading import Lock
from time import monotonic, sleep
from typing import Any

from autopts.pybtp.types import EventTimeoutError
from autopts.utils import raise_on_global_end

# Whether a timeout on an expected event fails the test case
_fail_on_event_timeout: bool = False


def set_fail_on_event_timeout(enabled: bool) -> None:
    """Set whether a timeout on an expected event fails the test case.

    enabled -- True to raise EventTimeoutError on a timeout, False to only
               log it
    """
    global _fail_on_event_timeout
    _fail_on_event_timeout = enabled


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


def _describe(condition: Callable) -> str:
    """Return the source of the condition, or its repr if not available."""
    try:
        return inspect.getsource(condition).strip()
    except (OSError, TypeError):
        return repr(condition)


def check_iut_alive() -> None:
    """Raises IUTExitedError if the process of a running IUT has ended."""
    # Imported here, as btp imports the stack
    from autopts.pybtp.btp import get_iut_method

    iut = get_iut_method()
    if hasattr(iut, 'check_alive'):
        iut.check_alive()


def _on_timeout(timeout: float, condition: Callable,
                event_queue: Iterable | None = None) -> None:
    """Handle a timeout on an event.

    timeout -- the timeout in seconds
    condition -- the condition the event was expected to meet
    event_queue -- the received events, logged to help with debugging
    """
    msg = (f"Timeout after {timeout} seconds while waiting for event "
           f"with condition {_describe(condition)}")
    if event_queue is not None:
        msg += f", received events: {list(event_queue)}"

    logging.error(msg)
    if _fail_on_event_timeout:
        raise EventTimeoutError(msg)


def wait_for_event(timeout: float, test: Callable, *args: Any, **kwargs: Any) -> Any:
    """Wait until test returns a true value.

    timeout -- the timeout in seconds
    test -- called with args and kwargs until it returns a true value

    Returns the result of test, or False on a timeout. Raises
    EventTimeoutError on a timeout if enabled by set_fail_on_event_timeout(),
    so a caller that expects the timeout has to catch it.
    """
    deadline = monotonic() + timeout

    while True:
        raise_on_global_end()
        check_iut_alive()

        result = test(*args, **kwargs)
        if result:
            return result

        if monotonic() >= deadline:
            break

        sleep(0.1)

    _on_timeout(timeout, test)
    return False


def wait_event_with_condition(event_queue: list, condition_cb: Callable,
                              timeout: float, remove: bool) -> Any:
    """Wait for an event in event_queue that meets condition_cb.

    event_queue -- the queue of received events
    condition_cb -- called with the event, unpacked if it is a tuple
    timeout -- the timeout in seconds
    remove -- True to remove the found event from event_queue

    Returns the found event, or None on a timeout. Raises EventTimeoutError
    on a timeout if enabled by set_fail_on_event_timeout(), so a caller that
    expects the timeout has to catch it.
    """
    deadline = monotonic() + timeout

    while True:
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

        if monotonic() >= deadline:
            break

        # TODO: Use wait() and notify() from threading.Condition
        #  instead of sleep()
        sleep(0.1)

    _on_timeout(timeout, condition_cb, event_queue)
    return None
