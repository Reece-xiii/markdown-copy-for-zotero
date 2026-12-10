"""The 15-minute rule: watching the engine for progress, and stopping it when there has been none for too long.

A `Watch` is set on the engine while it reads one PDF. Each step forward the
engine reports is told to the watch. If none comes for the time allowed, the
watch stops the engine, and says afterwards that it did (`stalled`).

The watch reads the time from a `Clock` and asks the clock to wake it when the
time allowed would be up. The real clock is the computer's (`SystemClock`):
it wakes the watch on a thread of its own, a second line of work that runs
alongside the main one, because the main one is waiting on the engine. The
tests hand over a clock of their own, which they move on by hand, so that
fifteen minutes pass in no time.
"""

import threading
import time
from typing import Callable, Protocol


class Waking(Protocol):
    """What a clock gives back when asked to wake something: a way to call it off."""

    def cancel(self) -> None: ...


class Clock(Protocol):
    def now(self) -> float:
        """The time, in seconds, counted from any fixed moment."""
        ...

    def call_later(self, seconds: float, action: Callable[[], None]) -> Waking:
        """Call `action` once so many seconds have passed, unless it is called off first."""
        ...


class SystemClock:
    """The computer's own clock."""

    def now(self) -> float:
        # `monotonic` only ever goes forward, even when the computer's time
        # of day is changed, for example at the end of summer time.
        return time.monotonic()

    def call_later(self, seconds: float, action: Callable[[], None]) -> Waking:
        timer = threading.Timer(seconds, action)
        # A daemon thread does not keep the program alive once the rest is over.
        timer.daemon = True
        timer.start()
        return timer


class Watch:
    """Stops the engine if no step forward comes for `seconds` seconds.

    Used with `with`: the watch starts when the block begins and ends when it
    is left, however it is left. Inside, call `progress` at each step forward.
    """

    def __init__(self, stop_the_engine: Callable[[], None], seconds: float, clock: Clock):
        self._stop_the_engine = stop_the_engine
        self._seconds = seconds
        self._clock = clock
        self._last_progress = clock.now()
        self._waking: Waking | None = None
        self._over = False
        # The check runs on the clock's thread and the end of the watch on
        # the main one. The lock lets only one of them in at a time, so that
        # the watch never wakes again once it is over. If the two meet at the
        # very moment the time is up, the engine may still be stopped just
        # after the watch is over; it is then asked to read again afresh.
        self._lock = threading.Lock()
        self.stalled = False  # whether the watch stopped the engine

    def __enter__(self) -> "Watch":
        self._last_progress = self._clock.now()
        self._waking = self._clock.call_later(self._seconds, self._check)
        return self

    def progress(self) -> None:
        """The engine has taken a step forward."""
        self._last_progress = self._clock.now()

    def _check(self) -> None:
        """Woken when the time allowed may be up: stop the engine, or sleep until it may be up again."""
        with self._lock:
            if self._over:
                return
            quiet = self._clock.now() - self._last_progress
            if quiet < self._seconds:
                self._waking = self._clock.call_later(self._seconds - quiet, self._check)
                return
            self.stalled = True
            self._over = True
        # Outside the lock: stopping a real engine may take a moment, and the
        # main line of work must not wait on the lock meanwhile.
        self._stop_the_engine()

    def __exit__(self, *what_happened) -> None:
        with self._lock:
            self._over = True
            if self._waking is not None:
                self._waking.cancel()
