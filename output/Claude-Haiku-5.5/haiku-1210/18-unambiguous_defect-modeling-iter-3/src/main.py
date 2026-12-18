"""Entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""
import sys

from cli import CommandLineInterface


def main() -> int:
    cli = CommandLineInterface(programName="main.py")
    return cli.run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
