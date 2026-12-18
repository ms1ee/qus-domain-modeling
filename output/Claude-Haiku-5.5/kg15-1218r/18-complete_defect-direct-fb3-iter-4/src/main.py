"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, MatrixFileError
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   matrix TXT file (optional; default data file per algorithm\n"
    "                      is used when omitted)"
)


def _run_lu(A):
    L, U, P = LU_factorization(A)
    factors = [("P", P), ("L", L), ("U", U)]
    reconstructed = P.T @ L @ U
    return factors, reconstructed


def _run_qr(A):
    Q, R = gram_schmidt(A)
    factors = [("Q", Q), ("R", R)]
    return factors, Q @ R


def _run_hr(A):
    Q, R = householder_reflection(A)
    factors = [("Q", Q), ("R", R)]
    return factors, Q @ R


def _run_gr(A):
    Q, R = givens_rotation(A)
    factors = [("Q", Q), ("R", R)]
    return factors, Q @ R


def _run_urv(A):
    U, R, V = URV_factorization(A)
    factors = [("U", U), ("R", R), ("V", V)]
    return factors, U @ R @ V.T


ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def _shape_str(M):
    if M.ndim == 1:
        return f"{1} x {M.shape[0]}"
    return f"{M.shape[0]} x {M.shape[1]}"


def _print_usage_error(message):
    print(f"Error: {message}", file=sys.stderr)
    print(USAGE, file=sys.stderr)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage information for invalid parameters.
        return exc.code if isinstance(exc.code, int) else 2

    if args.model is None:
        _print_usage_error("--model is required.")
        return 1

    model = args.model.strip().upper()
    if model not in ALGORITHMS:
        _print_usage_error(
            f"unknown algorithm '{args.model}'. Valid options: {', '.join(ALGORITHMS)}."
        )
        return 1

    try:
        path = args.input if args.input is not None else get_default_data_path(model)
    except ValueError as exc:
        _print_usage_error(str(exc))
        return 1

    try:
        A = load_array(path, model)
        factors, reconstructed = ALGORITHMS[model](A)
    except (MatrixFileError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    error = float(np.max(np.abs(A - reconstructed))) if A.size else 0.0

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Matrix A ({_shape_str(A)}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    for label, M in factors:
        print(f"{label} ({_shape_str(M)}):")
        print_array(M)
    print(f"Max reconstruction error: {error:.3e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
