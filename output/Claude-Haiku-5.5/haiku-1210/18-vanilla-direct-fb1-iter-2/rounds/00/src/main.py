"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _run_lu(A):
    L, U, P = LU_factorization(A)
    residual = P @ A - L @ U
    return [("L", L), ("U", U), ("P", P)], residual


def _run_qr(A):
    Q, R = gram_schmidt(A)
    residual = A - Q @ R
    return [("Q", Q), ("R", R)], residual


def _run_hr(A):
    Q, R = householder_reflection(A)
    residual = A - Q @ R
    return [("Q", Q), ("R", R)], residual


def _run_gr(A):
    Q, R = givens_rotation(A)
    residual = A - Q @ R
    return [("Q", Q), ("R", R)], residual


def _run_urv(A):
    U, R, V = URV_factorization(A)
    residual = A - U @ R @ V.T
    return [("U", U), ("R", R), ("V", V)], residual


# Registry of algorithms: model name -> runner returning (outputs, residual).
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def _print_usage_error(message):
    print(f"Error: {message}", file=sys.stderr)
    print(f"Usage: {USAGE}", file=sys.stderr)
    print(f"Available models: {', '.join(VALID_MODELS)}", file=sys.stderr)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(VALID_MODELS),
        default="LU",
        help="decomposition algorithm (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse has already printed usage/error information.
        return exc.code if isinstance(exc.code, int) else 2

    model = args.model
    path = args.input_path if args.input_path else default_data_path()

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        _print_usage_error(f"input file not found: '{path}'")
        return 1
    except IsADirectoryError:
        _print_usage_error(f"input path is a directory, not a file: '{path}'")
        return 1
    except PermissionError:
        _print_usage_error(f"permission denied reading input file: '{path}'")
        return 1
    except OSError as exc:
        _print_usage_error(f"cannot read input file '{path}': {exc.strerror or exc}")
        return 1
    except ValueError as exc:
        _print_usage_error(f"invalid matrix data in '{path}': {exc}")
        return 1

    print(f"Algorithm: {model}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    try:
        outputs, residual = ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1

    for name, matrix in outputs:
        print(f"{name}:")
        print_array(matrix)

    print(f"Reconstruction error (max abs): {float(np.max(np.abs(residual))) if residual.size else 0.0:.2e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
