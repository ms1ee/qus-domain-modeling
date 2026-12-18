"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (default: LU)
    --input  path to a matrix TXT file (default: data/matrix.txt)
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        sys.stderr.write("Run 'python main.py -h' for help.\n")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit: LU, QR, HR, GR, URV.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default="LU",
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=default_data_path(),
        metavar="FILE_PATH",
        help="path to matrix data file (default: %(default)s)",
    )
    return parser


def _run_lu(A):
    L, U, P = LU_factorization(A)
    print("Permutation matrix P (P @ A = L @ U):")
    print_array(P)
    print("Lower triangular matrix L:")
    print_array(L)
    print("Upper triangular matrix U:")
    print_array(U)


def _run_qr(A):
    Q, R = gram_schmidt(A)
    print("Orthogonal matrix Q:")
    print_array(Q)
    print("Upper triangular matrix R (A = Q @ R):")
    print_array(R)


def _run_hr(A):
    Q, R = householder_reflection(A)
    print("Orthogonal matrix Q:")
    print_array(Q)
    print("Upper triangular matrix R (A = Q @ R):")
    print_array(R)


def _run_gr(A):
    Q, R = givens_rotation(A)
    print("Orthogonal matrix Q:")
    print_array(Q)
    print("Upper triangular matrix R (A = Q @ R):")
    print_array(R)


def _run_urv(A):
    U, R, V = URV_factorization(A)
    print("Orthogonal matrix U:")
    print_array(U)
    print("Middle matrix R (A = U @ R @ V.T):")
    print_array(R)
    print("Orthogonal matrix V:")
    print_array(V)


# Registry of algorithms: adding a new algorithm only requires a new entry here
# (and a matching entry in SUPPORTED_MODELS), leaving the CLI interface intact.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        A = load_array(args.input, args.model)
    except FileNotFoundError:
        print(f"Error: file not found: '{args.input}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{args.input}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{args.input}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid text file: '{args.input}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{args.input}': {exc.strerror or exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{args.input}': {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print(f"Rank of matrix: {rank_of_matrix(A)}")

    try:
        ALGORITHMS[args.model](A)
    except ValueError as exc:
        print(f"Error: {args.model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
