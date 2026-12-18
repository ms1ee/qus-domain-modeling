"""Error reporting and usage instructions."""

import sys

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "                     (optional; all algorithms are run when omitted)\n"
    "  --input FILE_PATH  matrix data file, whitespace-separated values\n"
    "                     (optional; defaults to data/matrix.txt)\n"
    "  -h, --help         show this help message"
)


class ErrorHandler:
    def __init__(self, usageText=USAGE_TEXT):
        self.usageText = usageText

    def usage(self):
        return self.usageText

    def report_usage(self, message=None):
        if message:
            print(f"Error: {message}", file=sys.stderr)
        print(self.usageText, file=sys.stderr)

    def report_file_error(self, path, exc):
        if isinstance(exc, FileNotFoundError):
            print(f"Error: file not found: '{path}'", file=sys.stderr)
        else:
            print(f"Error reading '{path}': {exc}", file=sys.stderr)

    def report_error(self, message):
        print(f"Error: {message}", file=sys.stderr)
