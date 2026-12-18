"""Error reporting: usage instructions and clear error messages."""

import sys

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  matrix data file (space- or comma-separated values,\n"
    "           lines starting with '#' are comments)\n"
)


def print_usage(stream=None):
    """Print usage instructions."""
    print(USAGE_TEXT, end="", file=stream or sys.stdout)


def print_error(message, stream=None):
    """Print a clear error message."""
    print(f"Error: {message}", file=stream or sys.stderr)
