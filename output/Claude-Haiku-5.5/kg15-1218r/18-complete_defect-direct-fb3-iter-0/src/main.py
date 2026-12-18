"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the project's default data file (src/data/matrix.txt).
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix
from utils.paths import default_input_path, DEFAULT_MODEL


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation, P @ A = L @ U)", P),
            ("L", L),
            ("U", U)]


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


# Registry of algorithms. Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def _print_usage_and_exit(message):
    print(f"Usage: {USAGE}", file=sys.stderr)
    print(f"Error: {message}", file=sys.stderr)
    print("Supported algorithms: " + ", ".join(sorted(ALGORITHMS)), file=sys.stderr)
    sys.exit(2)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument("--model", default=None,
                        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)")
    parser.add_argument("--input", default=None,
                        help="path to the matrix data file (TXT)")
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        # argparse already printed its error and usage; re-raise with exit code 2.
        raise

    model = (args.model if args.model is not None else DEFAULT_MODEL).strip().upper()
    if model not in ALGORITHMS or model not in SUPPORTED_MODELS:
        _print_usage_and_exit(f"invalid algorithm '{args.model}'.")

    input_path = args.input if args.input is not None else default_input_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{input_path}' is not a valid UTF-8 text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[model](A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Matrix A ({A.shape[0]} x {A.shape[1]}):")
    print_array(A)
    print()
    for label, matrix in results:
        print(f"{label} ({matrix.shape[0]} x {matrix.shape[1]}):")
        print_array(matrix)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
