"""Entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""
import sys

from cli import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
