"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model   LU, QR, HR, GR or URV
    --input   path to a matrix TXT file (defaults to data/matrix.txt)
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import (
    SUPPORTED_MODELS,
    get_default_data_path,
    load_array,
)
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM   one of: LU, QR, HR, GR, URV\n"
    "  --input  FILE_PATH   matrix data file (default: data/matrix.txt)\n"
)


class _UsageParser(argparse.ArgumentParser):
    """ArgumentParser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE)
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: data/matrix.txt)",
    )
    return parser


def _run_lu(A):
    L, U, P = LU_factorization(A)
    print("Algorithm: LU decomposition (P @ A = L @ U)")
    print("P:")
    print_array(P)
    print("L:")
    print_array(L)
    print("U:")
    print_array(U)
    return A


def _run_qr(A):
    Q, R = gram_schmidt(A)
    print("Algorithm: QR decomposition by Gram-Schmidt (A = Q @ R)")
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    return A


def _run_hr(A):
    Q, R = householder_reflection(A)
    print("Algorithm: Orthogonal reduction by Householder reflections (A = Q @ R)")
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    return A


def _run_gr(A):
    Q, R = givens_rotation(A)
    print("Algorithm: Orthogonal reduction by Givens rotations (A = Q @ R)")
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    return A


def _run_urv(A):
    U, R, V = URV_factorization(A)
    print("Algorithm: URV decomposition (A = U @ R @ V.T)")
    print("U:")
    print_array(U)
    print("R:")
    print_array(R)
    print("V:")
    print_array(V)
    return A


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

    if args.model is None:
        sys.stderr.write(USAGE)
        sys.stderr.write("error: --model is required. Choose one of: "
                         + ", ".join(SUPPORTED_MODELS) + "\n")
        return 2

    model = args.model.strip().upper()
    if model not in ALGORITHMS:
        sys.stderr.write(USAGE)
        sys.stderr.write(
            f"error: invalid model '{args.model}'. Choose one of: "
            + ", ".join(SUPPORTED_MODELS) + "\n"
        )
        return 2

    input_path = args.input if args.input is not None else get_default_data_path()
    if args.input is None:
        print(f"No --input given, using default data file: {input_path}")

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as e:
        print(f"File error: {e}", file=sys.stderr)
        return 1
    except (IsADirectoryError, PermissionError, OSError) as e:
        print(f"File error: {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"Data error: {e}", file=sys.stderr)
        return 1

    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()

    try:
        ALGORITHMS[model](A)
    except ValueError as e:
        print(f"Computation error: {e}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as e:
        print(f"Linear algebra error: {e}", file=sys.stderr)
        return 1

    print()
    print(f"Rank: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
