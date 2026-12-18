"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If FILE_PATH is omitted, the default data file is used.
"""

import argparse
import sys

from model import DECOMPOSITIONS, MODEL_NAMES
from utils.matrixFromFile import load_array, get_default_data_path, MatrixFileError
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=list(MODEL_NAMES),
        metavar="ALGORITHM",
        help="decomposition algorithm: " + ", ".join(MODEL_NAMES) + " (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to a whitespace-separated TXT matrix file "
             "(default: data/matrix.txt in the project root)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)  # prints usage and exits 2 on invalid parameters

    path = args.input if args.input is not None else get_default_data_path()

    try:
        A = load_array(path, args.model)
    except (OSError, MatrixFileError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    fn, labels = DECOMPOSITIONS[args.model]
    try:
        results = fn(A)
    except (ValueError, ArithmeticError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        sys.exit(1)

    if len(results) != len(labels):
        print("Error: unexpected decomposition output.", file=sys.stderr)
        sys.exit(1)

    print(f"Algorithm: {args.model}")
    print(f"Input file: {path}")
    print()
    print("Input matrix A:")
    print_array(A)
    print()
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
