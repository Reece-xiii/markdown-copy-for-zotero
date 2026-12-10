"""A small engine for the tests of the engine in its own process (`mdcopy/engine_process.py`).

It runs in a process of its own, where the test cannot reach it, so what it
does is told by the name of the PDF it is asked to read:

- `steps.pdf`: it reports a step for each page and gives each page back;
- `hangs.pdf`: it reports one step, then makes no progress ever again;
- `fails.pdf`: it fails and says why (`EngineFailure`);
- `breaks.pdf`: it breaks in a way nobody foresaw (`RuntimeError`);
- `dies.pdf`: its process ends then and there, as when the computer runs out
  of memory.

The body of each page says which process read it and how often the engine
had been loaded by then, so that a test can tell whether the process was the
same one and the engine loaded once. It opens no file.
"""

import os
import time
from pathlib import Path
from typing import Callable, Sequence

from mdcopy.engine import EngineDescription, EngineFailure, PageResult, Progress, ReadingSettings


class EngineForAProcess:
    def __init__(self):
        self.loads = 0

    def describe(self) -> EngineDescription:
        return EngineDescription(name="engine for a process", version="1")

    def load(self, report: Callable[[Progress], None]) -> None:
        report(Progress("loading the engine", 0, 1))
        self.loads += 1
        report(Progress("loading the engine", 1, 1))

    def page_count(self, pdf: Path) -> int:
        return 3

    def read_pages(
        self,
        pdf: Path,
        physical_pages: Sequence[int],
        report: Callable[[Progress], None],
        how: ReadingSettings,
    ) -> list[PageResult]:
        name = Path(pdf).name
        if name == "fails.pdf":
            raise EngineFailure("The engine could not open the PDF.")
        if name == "breaks.pdf":
            raise RuntimeError("a fault in the engine")
        if name == "dies.pdf":
            os._exit(3)
        if name == "hangs.pdf":
            report(Progress("reading pages", 0, len(physical_pages)))
            while True:
                time.sleep(1)
        results = []
        for page in physical_pages:
            results.append(
                PageResult(page, f"read in process {os.getpid()}, loaded {self.loads} times")
            )
            report(Progress("reading pages", len(results), len(physical_pages)))
        return results

    def stop(self) -> None:
        pass

    def close(self) -> None:
        pass
