"""The engine's model files, fetched before any PDF is converted.

The install script's last step (`install.py`) runs this with the private
environment's Python, where the engine is installed:

    python -m mdcopy.model_files --missing   says what is not there yet
    python -m mdcopy.model_files             fetches it, and shows how far it is

It is no command of the tool's. Without it, the engine fetches the same files
the first time it is loaded for a PDF; this is the same fetch, done sooner,
and nothing is loaded.

Like the install script itself it is checked by hand, on the reference
machine: no automated test reaches it, since it needs the engine.
"""

import json
import os
import sys
import threading

from mdcopy import marker_engine, run_display
from mdcopy.stalls import SystemClock


def main(arguments: list[str]) -> int:
    if arguments == ["--missing"]:
        _say_what_is_missing()
        return 0
    if arguments:
        print("This takes --missing, or nothing.")
        return 2
    return _fetch()


def _say_what_is_missing() -> None:
    """One line for the install script to read, as JSON: sizes in bytes, 0 for what is there."""
    missing = marker_engine.to_fetch()
    print(
        json.dumps(
            {
                "model_files_bytes": missing.model_files_bytes,
                "model_sets_missing": len(missing.model_sets),
                "font_file_bytes": missing.font_file_bytes,
                "folder": str(missing.folder),
            }
        ),
        flush=True,
    )


def _fetch() -> int:
    """Fetch what is missing, showing how far it is. Ctrl+C ends the process there and then.

    The fetch runs on a thread of its own, and the main one only waits for
    it, a fifth of a second at a time, so that it hears Ctrl+C. Left on the
    main thread, the fetch would not stop for a long while: Surya fetches the
    files of a set on threads and waits for every one of them, the largest
    1.4 GB, and on Windows that wait takes no notice of Ctrl+C (seen with a
    stand-in for the fetch: it ended when its files were done, 33 seconds
    after Ctrl+C). Ending the process leaves what was fetched of that set in
    the temporary folder; the sets that are whole are kept. The install
    script hears the same Ctrl+C, and says what it means.
    """
    window = sys.stdout
    _send_the_engines_own_output_nowhere()
    exit_codes = []

    def fetch() -> None:
        try:
            with run_display.outside_a_run(window, SystemClock()) as show:
                marker_engine.fetch_model_files(show)
        except Exception as error:
            # Whatever stopped Surya or Marker: no connection, a server that
            # refuses, a full disk. The install script says what to do next.
            print(f"  The engine's own words: {error}", file=window, flush=True)
            exit_codes.append(1)
        else:
            exit_codes.append(0)

    fetching = threading.Thread(target=fetch, daemon=True)
    fetching.start()
    try:
        while fetching.is_alive():
            fetching.join(0.2)
    except KeyboardInterrupt:
        # Not `sys.exit`: Python would first wait for Surya's threads.
        os._exit(1)
    return exit_codes[0] if exit_codes else 1


def _send_the_engines_own_output_nowhere() -> None:
    """Surya's progress bars, a bar for each file, and its messages would muddle the one line shown.

    They go to the error output, which is sent nowhere: Python's own, and
    what the libraries under it write straight to the window (`dup2` puts
    "nowhere" in the place of output number 2). `engine_process.py` does the
    same for a run.
    """
    nowhere = open(os.devnull, "w", encoding="utf-8")
    sys.stderr = nowhere
    try:
        os.dup2(nowhere.fileno(), 2)
    except OSError:
        pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
