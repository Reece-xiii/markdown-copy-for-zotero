"""When the PDF engine cannot start, `convert` says so in plain words and points to `mdcopy doctor`.

The engine is first asked about itself before the run begins. If its process
breaks then (PyTorch that cannot load, say), the user does not see Python's
own report of the error; the log of the run keeps it.
"""

from unittest import mock

from mdcopy.engine_process import EngineBroke
from tests.standins import made_up_library as made_up
from tests.support import CommandTest


class AnEngineThatBreaksWhenAskedAboutItself(CommandTest):
    def test_convert_says_the_engine_could_not_start_and_points_to_doctor(self):
        broke = EngineBroke("OSError: a library of PyTorch could not be loaded")
        with mock.patch.object(self.engine, "describe", side_effect=broke):
            report = self.mdcopy("convert", made_up.FOG_CITATION_KEY)

        self.assertEqual(
            report.errors,
            "The engine could not start. Nothing was converted.\n"
            "  To see what is wrong: mdcopy doctor\n",
        )
        # It stands apart from what was printed before it.
        self.assertTrue(
            report.output.endswith("  To change one: mdcopy settings <name> <value>\n\n"),
            report.output,
        )
        self.assertNotIn("Traceback", report.text)
        self.assertEqual(report.exit_code, 1)
        self.assertEqual(self.attachments_copied(), set())
