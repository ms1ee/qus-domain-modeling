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
from utils.matrixFromFile import load_array, get_default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def _print_section(title, matrix):
    print(f"{title}:")
    print_array(matrix)
    print()


def _run_lu(A):
    L, U, P = LU_factorization(A)
    _print_section("P (permutation)", P)
    _print_section("L", L)
    _print_section("U", U)


def _run_qr(A):
    Q, R = gram_schmidt(A)
    _print_section("Q", Q)
    _print_section("R", R)


def _run_hr(A):
    Q, R = householder_reflection(A)
    _print_section("Q", Q)
    _print_section("R", R)


def _run_gr(A):
    Q, R = givens_rotation(A)
    _print_section("Q", Q)
    _print_section("R", R)


def _run_urv(A):
    U, R, V = URV_factorization(A)
    _print_section("U", U)
    _print_section("R", R)
    _print_section("V", V)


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
        epilog="Example: python main.py --model QR --input src/data/matrix.txt",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=sorted(ALGORITHMS.keys()),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to matrix data file (default: %(default)s)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print(
            "main.py: error: --model is required. Choose one of: "
            + ", ".join(sorted(ALGORITHMS.keys())),
            file=sys.stderr,
        )
        return 2

    input_path = args.input if args.input is not None else get_default_path()

    try:
        A = load_array(input_path, args.model)
        print(f"Input file: {input_path}")
        print(f"Algorithm: {args.model}")
        print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
        print(f"Rank of A: {rank_of_matrix(A)}")
        print()
        ALGORITHMS[args.model](A)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading: {input_path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
