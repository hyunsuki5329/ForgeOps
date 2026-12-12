"""Share the remaining execution time across Git, verification and inference."""

from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
import time


_deadline = ContextVar("patch_work_deadline", default=None)


@contextmanager
def work_deadline(deadline):
    token = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def remaining_timeout(command, maximum):
    deadline = _deadline.get()
    if deadline is None:
        return maximum
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise subprocess.TimeoutExpired(command, 0)
    return min(maximum, remaining)
