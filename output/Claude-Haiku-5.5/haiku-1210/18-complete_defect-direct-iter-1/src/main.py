"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

Algorithms: LU, QR, HR, GR, URV
"""

import argparse
import os
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def _decompose_lu(A):
    L, U, P = LU_factorization(A)
    return [("L", L), ("U", U), ("P", P)]


def _decompose_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _decompose_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _decompose_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _decompose_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


# Registry: adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": _decompose_lu,
    "QR": _decompose_qr,
    "HR": _decompose_hr,
    "GR": _decompose_gr,
    "URV": _decompose_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit.",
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
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: data file for the chosen model)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)  # prints usage and exits 2 on invalid args

    model = args.model
    path = args.input_path
    if path is None:
        try:
            path = default_data_path(model)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            print(f"Usage: {USAGE}", file=sys.stderr)
            return 1

    try:
        A = load_array(path, model)
    except FileNotFoundError as e:
        if args.input_path is None:
            print(
                f"Error: default data file not found: '{path}'. "
                "Please provide one with --input FILE_PATH.",
                file=sys.stderr,
            )
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    try:
        factors = ALGORITHMS[model](A)
    except ValueError as e:
        print(f"Error: {model} decomposition failed: {e}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {os.path.abspath(path)}")
    print(f"Matrix A ({A.shape[0]} x {A.shape[1]}):")
    print_array(A)
    for label, M in factors:
        print(f"{label} ({M.shape[0]} x {M.shape[1]}):")
        print_array(M)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
