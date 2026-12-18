"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
"""

import argparse
import os
import sys

import numpy as np

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_file_path, MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM   one of: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input  FILE_PATH   whitespace-separated matrix file "
    "(default: src/data/matrix.txt)"
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        epilog=USAGE_TEXT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(MODELS),
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file (default: src/data/matrix.txt)",
    )
    return parser


def decompose(model, A):
    """Run the selected decomposition.

    Returns a list of (label, matrix) pairs for display and a reconstruction
    error value (maximum absolute residual).
    """
    if model == "LU":
        L, U, P = LU_factorization(A)
        residual = np.max(np.abs(P @ A - L @ U)) if A.size else 0.0
        return [("P", P), ("L", L), ("U", U)], residual

    if model in ("QR", "HR", "GR"):
        if model == "QR":
            Q, R = gram_schmidt(A)
        elif model == "HR":
            Q, R = householder_reflection(A)
        else:
            Q, R = givens_rotation(A)
        residual = np.max(np.abs(Q @ R - A)) if A.size else 0.0
        return [("Q", Q), ("R", R)], residual

    if model == "URV":
        U, R, V = URV_factorization(A)
        residual = np.max(np.abs(U @ R @ V.T - A)) if A.size else 0.0
        return [("U", U), ("R", R), ("V", V)], residual

    raise ValueError(f"unsupported model '{model}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    path = args.input if args.input is not None else default_file_path()

    try:
        A = load_array(path, args.model)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load matrix from '{path}': {exc}", file=sys.stderr)
        return 1

    try:
        factors, residual = decompose(args.model, A)
    except ValueError as exc:
        print(f"Error: {args.model} decomposition failed: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: numerical failure in {args.model}: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    for label, matrix in factors:
        print(f"Matrix {label}:")
        print_array(matrix)
    print(f"Maximum reconstruction error: {residual:.6e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
