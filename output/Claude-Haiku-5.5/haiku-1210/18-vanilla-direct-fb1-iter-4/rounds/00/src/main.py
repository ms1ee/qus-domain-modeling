"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)
    --input  Path to a whitespace-separated matrix TXT file
             (default: <project>/data/matrix.txt)
"""
import argparse
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_input_path, VALID_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P", P), ("L", L), ("U", U)]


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


DISPATCH = {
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
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(VALID_MODELS),
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space-separated values, '#' comments allowed)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)  # invalid parameters -> usage + error, exit 2

    path = args.input if args.input is not None else default_input_path()

    try:
        A = load_array(path, args.model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        results = DISPATCH[args.model](A)
        rank = rank_of_matrix(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {args.model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {path}")
    print("Input matrix A:")
    print_array(A)
    for label, matrix in results:
        print(f"{label}:")
        print_array(matrix)
    print(f"Rank of A: {rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
