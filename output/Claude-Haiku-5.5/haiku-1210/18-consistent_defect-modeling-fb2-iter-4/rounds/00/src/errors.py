"""Error reporting utilities for the command-line interface."""

import sys


class ErrorHandler:
    """Prints usage instructions and clear error messages to stderr."""

    usageMessage = (
        "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        "  --model  Decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
        "  --input  Matrix data file path (default: configured default data path)\n"
        "  -h       Show this usage message\n"
        "Matrix files: numbers separated by spaces or commas, one row per line;\n"
        "lines starting with '#' and blank lines are ignored."
    )

    def __init__(self, usage_message=None):
        self.usageMessage = usage_message if usage_message is not None else self.usageMessage

    def print_usage(self):
        print(self.usageMessage)

    def report_invalid_parameters(self, detail):
        print("Error: invalid parameters: {}".format(detail), file=sys.stderr)
        print(self.usageMessage, file=sys.stderr)

    def report_file_error(self, detail):
        print("Error: file problem: {}".format(detail), file=sys.stderr)

    def report_computation_error(self, detail):
        print("Error: computation failed: {}".format(detail), file=sys.stderr)
