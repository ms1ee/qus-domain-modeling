"""Error reporting and usage instructions."""

import sys

USAGE_MESSAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  path to a TXT matrix file (space-separated values;\n"
    "           lines starting with '#' and blank lines are ignored)"
)


class ErrorHandler:
    """Prints error messages and usage instructions to stderr."""

    def __init__(self, usage_message=USAGE_MESSAGE):
        self.usage_message = usage_message

    def report(self, message):
        print(f"Error: {message}", file=sys.stderr)

    def print_usage(self):
        print(self.usage_message, file=sys.stderr)

    def report_with_usage(self, message):
        self.report(message)
        self.print_usage()
