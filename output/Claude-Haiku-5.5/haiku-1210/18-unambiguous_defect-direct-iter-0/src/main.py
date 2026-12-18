"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If --model is omitted, all
algorithms are run. If --input is omitted, the default data file is used.
"""

import argparse
import os
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import SUPPORTED_MODELS, default_data_path, load_array
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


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


ALGORITHM_RUNNERS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}

DESCRIPTIONS = {
    "LU": "LU decomposition (A = P^T L U)",
    "QR": "QR decomposition based on Gram-Schmidt",
    "HR": "QR decomposition based on Householder reduction",
    "GR": "QR decomposition based on Givens reduction",
    "URV": "URV decomposition (A = U R V^T)",
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit.",
        epilog="Models: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: all)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: %s)" % default_data_path(),
    )
    return parser


def run_model(model, path):
    """Load the matrix and run one decomposition, printing the results."""
    A = load_array(path, model)
    rows, cols = A.shape

    print(f"=== {model}: {DESCRIPTIONS[model]} ===")
    print(f"Input matrix ({rows} x {cols}), rank = {rank_of_matrix(A)}")
    print_array(A)
    print()

    for label, matrix in ALGORITHM_RUNNERS[model](A):
        print(f"{label}:")
        print_array(matrix)
        print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    path = args.input if args.input else default_data_path()
    if not os.path.isfile(path):
        if os.path.isdir(path):
            print(f"Error: expected a file but got a directory: '{path}'", file=sys.stderr)
        else:
            print(f"Error: matrix data file not found: '{path}'", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    models = [args.model] if args.model else list(SUPPORTED_MODELS)

    status = 0
    for model in models:
        try:
            run_model(model, path)
        except (OSError, ValueError, np.linalg.LinAlgError) as exc:
            print(f"Error [{model}]: {exc}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
