"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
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
from utils.matrixFromFile import load_array, default_data_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"
ALGORITHMS = ("LU", "QR", "HR", "GR", "URV")


def _print_section(title, A):
    print(f"{title}:")
    print_array(A)
    print()


def run_lu(A):
    L, U, P = LU_factorization(A)
    _print_section("P (permutation)", P)
    _print_section("L", L)
    _print_section("U", U)
    print(f"Check: max|PA - LU| = {np.max(np.abs(P @ A - L @ U)):.2e}")


def run_qr(A):
    Q, R = gram_schmidt(A)
    _print_section("Q", Q)
    _print_section("R", R)
    print(f"Check: max|A - QR| = {np.max(np.abs(A - Q @ R)):.2e}")


def run_hr(A):
    Q, R = householder_reflection(A)
    _print_section("Q", Q)
    _print_section("R", R)
    print(f"Check: max|A - QR| = {np.max(np.abs(A - Q @ R)):.2e}")


def run_gr(A):
    Q, R = givens_rotation(A)
    _print_section("Q", Q)
    _print_section("R", R)
    print(f"Check: max|A - QR| = {np.max(np.abs(A - Q @ R)):.2e}")


def run_urv(A):
    U, R, V = URV_factorization(A)
    _print_section("U", U)
    _print_section("R", R)
    _print_section("V", V)
    print(f"Check: max|A - U R V^T| = {np.max(np.abs(A - U @ R @ V.T)):.2e}")


# Registry of runners: adding a new algorithm only requires a new entry here.
RUNNERS = {
    "LU": run_lu,
    "QR": run_qr,
    "HR": run_hr,
    "GR": run_gr,
    "URV": run_urv,
}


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
        choices=ALGORITHMS,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="path to a whitespace-separated matrix TXT file "
             "(default: the built-in data file)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input else default_data_path()

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{input_path}'",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading: '{input_path}'",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}",
              file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()

    try:
        RUNNERS[args.model](A)
    except ValueError as exc:
        print(f"Error: {args.model} decomposition failed: {exc}",
              file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
