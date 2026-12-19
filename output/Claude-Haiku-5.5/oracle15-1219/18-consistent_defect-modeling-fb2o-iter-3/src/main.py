"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.data_storage import DataStorageManager
from utils.matrixFromFile import load_array, VALID_MODELS

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model  decomposition algorithm: {', '.join(VALID_MODELS)}\n"
    "  --input  path to a whitespace-separated matrix text file\n"
    "           (default: matrix.txt in the default data storage directory)\n"
)
DEFAULT_INPUT_NAME = "matrix.txt"


class UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE)
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = UsageParser(
        prog="python main.py",
        add_help=True,
        description="Matrix decomposition toolkit.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to matrix data file",
    )
    return parser


def print_result(model, A, result):
    print(f"Algorithm: {model}")
    print("Input matrix A:")
    print_array(A)
    for label, factor in zip(result.labels, result.factors):
        print(f"{label}:")
        print_array(factor)
    print(f"Rank: {result.rank}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")
    if args.model not in VALID_MODELS:
        parser.error(
            f"invalid model '{args.model}' (choose from {', '.join(VALID_MODELS)})"
        )

    input_path = args.input_path
    if input_path is None:
        input_path = DataStorageManager().default_file_path(DEFAULT_INPUT_NAME)

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading: {input_path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: {input_path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(args.model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print_result(args.model, A, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
