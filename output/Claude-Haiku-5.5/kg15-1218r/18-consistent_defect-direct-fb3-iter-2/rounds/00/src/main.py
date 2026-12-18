"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (default: run all algorithms)
    --input  matrix data file (default: data/matrix.csv under the project root)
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


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P", P), ("L", L), ("U", U)]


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


# Registry of algorithms: adding a new one only requires a new entry here.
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
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=sorted(ALGORITHMS.keys()),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: %(default)s)" if False else
             "matrix data file (default: data/matrix.csv)",
    )
    return parser


def run_model(model, input_path):
    """Load the matrix for the given model, run the decomposition and print results.

    Returns True on success, False on error (error message already reported).
    """
    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: cannot load matrix for {model} from '{input_path}': {exc}",
              file=sys.stderr)
        return False

    print(f"=== {model} decomposition ===")
    print(f"Input file: {input_path}")
    print(f"Rank of A: {rank_of_matrix(A)}")

    try:
        results = ALGORITHMS[model](A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return False

    for name, matrix in results:
        print(f"{name}:")
        print_array(matrix)
    print()
    return True


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input else default_data_path()
    models = [args.model] if args.model else list(ALGORITHMS.keys())

    ok = True
    for model in models:
        if model not in SUPPORTED_MODELS:
            print(f"Error: unsupported model '{model}'.", file=sys.stderr)
            print(f"Usage: {USAGE}", file=sys.stderr)
            return 2
        if not run_model(model, input_path):
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
