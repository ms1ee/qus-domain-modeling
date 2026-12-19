"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to data/matrix.txt inside the project directory.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write("Run 'python main.py -h' for more information.\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=list(MODELS),
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to a TXT matrix file (default: data/matrix.txt)",
    )
    return parser


def _run_algorithm(model, A):
    """Run the selected decomposition and return a list of (label, value) pairs.

    Each value is either a numpy matrix or a permutation matrix.
    """
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation)", P), ("L", L), ("U", U)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"unknown model '{model}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    input_path = args.input if args.input is not None else default_data_path("matrix.txt")

    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1

    try:
        results = _run_algorithm(model, A)
    except ValueError as exc:
        sys.stderr.write(f"error: {model} decomposition failed: {exc}\n")
        return 1
    except Exception as exc:  # numerical or unexpected failure
        sys.stderr.write(f"error: {model} decomposition failed: {exc}\n")
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print()
    print("Input matrix A:")
    print_array(A)

    for label, matrix in results:
        print()
        print(f"{label}:")
        print_array(matrix)

    print()
    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
