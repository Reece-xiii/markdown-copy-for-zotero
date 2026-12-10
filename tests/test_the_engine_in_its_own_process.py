"""The engine in a process of its own (`mdcopy/engine_process.py`).

The real engine runs in a second process, so that it can be stopped at any
moment without stopping the run. These tests put a small engine of their own
there (`tests/standins/engine_for_a_process.py`) and judge only what comes
back through the engine seam, and whether a process is left running. They
take real time: each starts a process or two, a second or so each.
"""

import multiprocessing
import os
import threading
import time
import traceback
import unittest
from pathlib import Path

from mdcopy.engine import EngineFailure, EngineStopped, ReadingSettings
from mdcopy.engine_process import EngineInItsOwnProcess
from tests.standins.engine_for_a_process import EngineForAProcess


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = EngineInItsOwnProcess(EngineForAProcess)
        self.addCleanup(self.engine.close)
        self.steps = []

    def read(self, pdf_name: str, pages=(1, 2, 3)):
        self.engine.load(self.steps.append)
        return self.engine.read_pages(Path(pdf_name), list(pages), self.steps.append, ReadingSettings())

    def assert_no_process_is_left(self):
        # `active_children` lists the processes this one started that are still running.
        self.assertEqual(multiprocessing.active_children(), [])


class ReadingInItsOwnProcess(EngineTest):
    def test_the_pages_are_read_in_another_process_and_each_step_is_reported(self):
        results = self.read("steps.pdf")

        self.assertEqual([result.physical_page for result in results], [1, 2, 3])
        self.assertNotIn(f"process {os.getpid()},", results[0].body)
        self.assertEqual(
            [(step.doing, step.done, step.of) for step in self.steps],
            [
                ("loading the engine", 0, 1),
                ("loading the engine", 1, 1),
                ("reading pages", 1, 3),
                ("reading pages", 2, 3),
                ("reading pages", 3, 3),
            ],
        )

    def test_it_is_loaded_once_and_the_same_process_reads_every_file(self):
        first = self.read("steps.pdf")
        second = self.read("steps.pdf", pages=(4,))

        self.assertEqual(second[0].body, first[0].body)
        self.assertIn("loaded 1 times", second[0].body)

    def test_it_describes_itself_and_counts_pages(self):
        self.assertEqual(self.engine.describe().name, "engine for a process")
        self.assertEqual(self.engine.page_count(Path("steps.pdf")), 3)


class StoppingIt(EngineTest):
    def test_a_stop_ends_a_read_that_makes_no_progress_at_once(self):
        def stop_from_another_thread(step):
            self.steps.append(step)
            if step.doing == "reading pages":
                # As the 15-minute rule does: from the clock's own thread.
                threading.Thread(target=self.engine.stop).start()

        self.engine.load(self.steps.append)
        started = time.monotonic()
        with self.assertRaises(EngineStopped):
            self.engine.read_pages(Path("hangs.pdf"), [1, 2], stop_from_another_thread, ReadingSettings())

        self.assertLess(time.monotonic() - started, 10)
        self.assert_no_process_is_left()

    def test_after_a_stop_it_reads_again_in_a_new_process_loaded_afresh(self):
        before = self.read("steps.pdf")
        self.engine.stop()

        after = self.read("steps.pdf")

        self.assertNotEqual(after[0].body, before[0].body)
        self.assertIn("loaded 1 times", after[0].body)


class WhenItGoesWrong(EngineTest):
    def test_a_failure_the_engine_names_arrives_as_such_and_the_process_goes_on(self):
        before = self.read("steps.pdf")

        with self.assertRaises(EngineFailure) as failed:
            self.read("fails.pdf")

        self.assertNotIsInstance(failed.exception, EngineStopped)
        self.assertEqual(str(failed.exception), "The engine could not open the PDF.")
        self.assertEqual(self.read("steps.pdf")[0].body, before[0].body)

    def test_an_error_nobody_foresaw_arrives_with_the_engine_s_own_report_of_it(self):
        with self.assertRaises(Exception) as broke:
            self.read("breaks.pdf")

        self.assertNotIsInstance(broke.exception, EngineFailure)
        self.assertIn("RuntimeError: a fault in the engine", str(broke.exception))
        # Python's report of the error, as the run's log gets it, shows where
        # in the engine it happened.
        report = "".join(traceback.format_exception(broke.exception))
        self.assertIn("engine_for_a_process.py", report)

    def test_a_process_that_ends_by_itself_fails_the_file_and_the_next_read_works(self):
        with self.assertRaises(EngineFailure) as failed:
            self.read("dies.pdf")

        self.assertNotIsInstance(failed.exception, EngineStopped)
        self.assertIn("ended unexpectedly", str(failed.exception))
        self.assertEqual(len(self.read("steps.pdf")), 3)


class LettingGoOfIt(EngineTest):
    def test_close_ends_the_process(self):
        self.read("steps.pdf")

        self.engine.close()

        self.assert_no_process_is_left()

    def test_an_interruption_while_it_reads_ends_the_process(self):
        # Ctrl+C reaches the tool as a KeyboardInterrupt, raised wherever it
        # is: here, while it waits for the engine's next step.
        def interrupted(step):
            if step.doing == "reading pages":
                raise KeyboardInterrupt

        self.engine.load(self.steps.append)
        with self.assertRaises(KeyboardInterrupt):
            self.engine.read_pages(Path("hangs.pdf"), [1], interrupted, ReadingSettings())

        self.assert_no_process_is_left()

    def test_nothing_is_started_until_it_is_asked_something(self):
        EngineInItsOwnProcess(EngineForAProcess)

        self.assert_no_process_is_left()
