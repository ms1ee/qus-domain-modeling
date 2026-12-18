"""Error reporting and usage instructions."""

import sys

USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV.
                      If omitted, all algorithms are run.
  --input FILE_PATH   Path to a TXT matrix file. Values may be separated by
                      spaces, tabs, commas or semicolons; lines starting with
                      '#' are comments. If omitted, the default data file
                      is used.
  -h, --help          Show this usage information and exit."""


class ErrorHandler:
    """Reports errors and usage instructions to the user."""

    def __init__(self, usage_text=USAGE_TEXT):
        self.usage_text = usage_text

    def report(self, message, stream=None):
        stream = stream or sys.stderr
        print(f"error: {message}", file=stream)

    def report_usage(self, message, stream=None):
        stream = stream or sys.stderr
        self.report(message, stream)
        print(self.usage_text, file=stream)

    def report_file_error(self, path, exc, stream=None):
        if isinstance(exc, FileNotFoundError):
            message = f"file not found: '{path}'"
        elif isinstance(exc, PermissionError):
            message = f"permission denied reading '{path}'"
        elif isinstance(exc, IsADirectoryError):
            message = f"'{path}' is a directory, not a matrix file"
        elif isinstance(exc, OSError):
            reason = exc.strerror or str(exc)
            message = f"cannot read '{path}': {reason}"
        else:
            message = f"invalid matrix data in '{path}': {exc}"
        self.report(message, stream)
