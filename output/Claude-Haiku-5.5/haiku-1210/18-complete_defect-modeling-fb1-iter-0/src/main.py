"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from model import (  # noqa: E402
    ALGORITHM_NAMES,
    OUTPUT_LABELS,
    decompose,
    supported_models,
    verify,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.matrixFromFile import get_default_data_path, load_array  # noqa: E402

USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        epilog="Algorithms: " + ", ".join(supported_models()),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=supported_models(),
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: LU",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: %(default)s)" if False else
        "matrix data file (default: src/data/matrix.txt)",
    )
    return parser


def usage_error(parser, message):
    parser.print_usage(sys.stderr)
    print(f"error: {message}", file=sys.stderr)
    print(f"Run 'python main.py --help' for usage instructions.", file=sys.stderr)
    return 2


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage/error for invalid parameters.
        return exc.code if isinstance(exc.code, int) else 2

    model = args.model
    input_path = args.input_path if args.input_path is not None else get_default_data_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        result = decompose(model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    verified = verify(model, A, result)
    labels = OUTPUT_LABELS[model]

    print(f"Algorithm: {model} - {ALGORITHM_NAMES[model]}")
    print(f"Input: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A:")
    print_array(A)
    for label, matrix in zip(labels, result):
        print(f"{label} ({matrix.shape[0]} x {matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank: {rank_of_matrix(A)}")
    print(f"Verified: {'yes' if verified else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
