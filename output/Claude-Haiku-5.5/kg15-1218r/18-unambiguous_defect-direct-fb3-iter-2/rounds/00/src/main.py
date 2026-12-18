"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

Run from the src/ directory (or any directory; the script adds its own
location to sys.path so the packages `model` and `utils` are importable).
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_file_path  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation)", P), ("L", L), ("U", U)]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


# Registry of algorithms: name -> runner returning labelled factor matrices.
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        epilog="ALGORITHM is one of: " + ", ".join(ALGORITHMS) +
               ". If --input is omitted, the default data file for the "
               "chosen algorithm is used.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS),
        default="LU",
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to a TXT matrix data file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    path = args.input_path if args.input_path else default_file_path(model)

    try:
        A = load_array(path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()

    try:
        factors = ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, matrix in factors:
        print(f"{label}:")
        print_array(matrix)
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
