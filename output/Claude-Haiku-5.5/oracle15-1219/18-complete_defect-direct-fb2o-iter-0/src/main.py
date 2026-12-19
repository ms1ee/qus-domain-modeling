"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --model is omitted, every algorithm is run in turn.
If --input is omitted, the default data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import (
    load_array,
    get_default_input_path,
    MatrixFileError,
    SUPPORTED_MODELS,
)
from utils.auxiliary import print_array, rank_of_matrix


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation, PA = LU)", P), ("L", L), ("U", U)]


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


# Registry of algorithms: name -> (description, runner).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": ("LU decomposition", _run_lu),
    "QR": ("QR decomposition (Gram-Schmidt)", _run_qr),
    "HR": ("Orthogonal reduction (Householder)", _run_hr),
    "GR": ("Orthogonal reduction (Givens)", _run_gr),
    "URV": ("URV decomposition", _run_urv),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage="python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]",
        description="Matrix decomposition toolkit.",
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
        help="path to the matrix data file (default: built-in data file)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    models = [args.model] if args.model else list(ALGORITHMS.keys())
    path = args.input if args.input else get_default_input_path()

    for name in models:
        description, runner = ALGORITHMS[name]
        try:
            A = load_array(path, name)
        except MatrixFileError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        print(f"=== {name}: {description} ===")
        try:
            results = runner(A)
        except (ValueError, ArithmeticError) as exc:
            print(f"Error: decomposition failed: {exc}", file=sys.stderr)
            return 1

        for label, matrix in results:
            print(f"{label}:")
            print_array(matrix)
            print()

        print(f"Rank of A: {rank_of_matrix(A)}")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
