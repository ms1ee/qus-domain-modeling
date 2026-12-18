"""Entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""
import sys

from cli import CommandLineInterface


def main(argv=None):
    """Run the command line interface and return the process exit code."""
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(argv)


if __name__ == "__main__":
    sys.exit(main())
