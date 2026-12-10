"""A stand-in for the clock, which the test moves on by hand.

The tool reads the time, and asks to be woken after so many seconds, through
a clock (see `mdcopy/stalls.py`). The real clock is the computer's. This one
stands still until something calls `advance`: then whatever asked to be woken
in that time is woken at once, in order, before `advance` returns. So fifteen
minutes pass in no time at all, and always in the same order.
"""

from dataclasses import dataclass
from typing import Callable


@dataclass
class _Waking:
    at: float  # the time on this clock at which to wake
    order: int  # which came first, among those due at the same time
    action: Callable[[], None]
    cancelled: bool = False

    def cancel(self) -> None:
        self.cancelled = True


class StandInClock:
    def __init__(self):
        self._now = 0.0
        self._wakings: list[_Waking] = []
        self._asked = 0

    def now(self) -> float:
        return self._now

    def call_later(self, seconds: float, action: Callable[[], None]) -> _Waking:
        self._asked += 1
        waking = _Waking(self._now + seconds, self._asked, action)
        self._wakings.append(waking)
        return waking

    def advance(self, seconds: float) -> None:
        """Let so many seconds pass, waking whatever is due on the way."""
        until = self._now + seconds
        while True:
            due = [w for w in self._wakings if not w.cancelled and w.at <= until]
            if not due:
                break
            first = min(due, key=lambda waking: (waking.at, waking.order))
            self._wakings.remove(first)
            self._now = max(self._now, first.at)
            first.action()
        self._now = until
