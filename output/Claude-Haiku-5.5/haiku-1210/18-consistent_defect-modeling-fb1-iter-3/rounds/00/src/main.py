"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

Run from the project root (or from src/) so that the `model`, `utils`
and `decomposition_service` modules can be imported.
"""

import argparse
import sys

from decomposition_service import ALGORITHM_CODES, decompose
from utils.auxiliary import print_array, print_array_full, rank_of_matrix
from utils.error_handler import USAGE_TEXT, print_error, print_usage
from utils.matrixFromFile import get_default_input_path, load_array


class _ToolkitArgumentParser(argparse.ArgumentParser):
    """Argument parser that reports invalid parameters with usage instructions."""

    def error(self, message):
        print_usage(stream=sys.stderr)
        print_error(message, stream=sys.stderr)
        sys.exit(2)


def build_parser():
    parser = _ToolkitArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=None,
        choices=ALGORITHM_CODES,
        metavar="ALGORITHM",
        help="decomposition algorithm: " + ", ".join(ALGORITHM_CODES),
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space- or comma-separated values; '#' starts a comment)",
    )
    return parser


def _print_result(name, matrix):
    print(f"{name}:")
    print_array(matrix)
    print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print_usage()
        print_error("the --model option is required")
        return 2

    input_path = args.input if args.input is not None else get_default_input_path()

    try:
        matrix = load_array(input_path, args.model)
    except FileNotFoundError as exc:
        print_error(str(exc))
        return 1
    except (OSError, ValueError) as exc:
        print_error(f"cannot load '{input_path}': {exc}")
        return 1

    try:
        factors = decompose(args.model, matrix)
    except ValueError as exc:
        print_error(f"{args.model} decomposition failed: {exc}")
        return 1

    print(f"Model: {args.model}")
    print(f"Input: {input_path}")
    print(f"Matrix size: {matrix.shape[0]} x {matrix.shape[1]}")
    print()

    for name, factor in factors:
        _print_result(name, factor)

    rank = rank_of_matrix(matrix)
    print(f"Rank: {rank}")
    print("Full-precision input matrix:")
    print_array_full(matrix)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
