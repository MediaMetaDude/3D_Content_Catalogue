"""Diagnostic launcher for startup failures in the DAZ 3D Content Catalogue.

Run debug_run.bat and share the resulting debug_startup.log if startup fails.
This file does not change the normal launcher or application behaviour.
"""
from __future__ import annotations

import datetime
import os
import sys
import traceback
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
LOG_PATH = APP_DIR / "debug_startup.log"


class Tee:
    """Write output to both the original stream and the diagnostic log."""
    def __init__(self, original, log_file):
        self.original = original
        self.log_file = log_file

    def write(self, value):
        self.original.write(value)
        self.log_file.write(value)
        self.log_file.flush()
        return len(value)

    def flush(self):
        self.original.flush()
        self.log_file.flush()

    def isatty(self):
        return getattr(self.original, "isatty", lambda: False)()

    @property
    def encoding(self):
        return getattr(self.original, "encoding", "utf-8")


def main() -> int:
    os.chdir(APP_DIR)
    with LOG_PATH.open("w", encoding="utf-8", errors="replace") as log_file:
        sys.stdout = Tee(sys.__stdout__, log_file)
        sys.stderr = Tee(sys.__stderr__, log_file)

        print("=" * 72)
        print("DAZ 3D Content Catalogue startup diagnostics")
        print("Started:", datetime.datetime.now().astimezone().isoformat())
        print("Application directory:", APP_DIR)
        print("Python executable:", sys.executable)
        print("Python version:", sys.version.replace("\n", " "))
        print("Working directory:", os.getcwd())
        print("Log file:", LOG_PATH)
        print("=" * 72)

        try:
            import main as catalogue_main
            print("Imported main.py successfully.")

            original_window = catalogue_main.MainWindow

            class DiagnosticMainWindow(original_window):
                def __init__(self, *args, **kwargs):
                    try:
                        super().__init__(*args, **kwargs)
                    except BaseException:
                        print("\nERROR while constructing MainWindow:")
                        traceback.print_exc()
                        raise

            catalogue_main.MainWindow = DiagnosticMainWindow
            result = catalogue_main.main()
            print("\nApplication main() returned:", result)
            return int(result or 0)
        except BaseException:
            print("\nFATAL startup exception:")
            traceback.print_exc()
            return 1
        finally:
            print("\nDiagnostics finished:", datetime.datetime.now().astimezone().isoformat())
            print("Full diagnostic log:", LOG_PATH)


if __name__ == "__main__":
    raise SystemExit(main())
