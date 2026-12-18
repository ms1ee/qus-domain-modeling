"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If --model is omitted, every
algorithm is run on the input matrix. If --input is omitted, the default
data file for each algorithm is used.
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


# Registry: algorithm name -> (runner, description). New algorithms can be
# added here without changing the command-line interface.
ALGORITHMS = {
    "LU": (_run_lu, "LU decomposition (P A = L U)"),
    "QR": (_run_qr, "QR decomposition based on Gram-Schmidt (A = Q R)"),
    "HR": (_run_hr, "Orthogonal reduction based on Householder reflection (A = Q R)"),
    "GR": (_run_gr, "Orthogonal reduction based on Givens rotation (A = Q R)"),
    "URV": (_run_urv, "URV decomposition (A = U R V^T)"),
}


def _model_type(value):
    return value.strip().upper()


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage="python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]",
        description="Matrix decomposition toolkit. Runs the selected decomposition "
                    "on a matrix read from a text file.",
    )
    parser.add_argument(
        "--model",
        type=_model_type,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: run all)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: the built-in data file "
             "for each algorithm)",
    )
    return parser


def run_model(model, input_path):
    """Run one algorithm. Returns True on success, False on failure."""
    runner, description = ALGORITHMS[model]
    path = input_path if input_path else default_data_path(model)

    try:
        A = load_array(path, model)
    except OSError as exc:
        reason = exc.strerror if exc.strerror else str(exc)
        print(f"Error: cannot read file '{path}': {reason}", file=sys.stderr)
        return False
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return False

    try:
        items = runner(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return False

    print(f"=== {model}: {description} ===")
    print("Input matrix A:")
    print_array(A)
    for name, matrix in items:
        print(f"{name}:")
        print_array(matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()
    return True


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    models = [args.model] if args.model else list(ALGORITHMS.keys())

    all_ok = True
    for model in models:
        if not run_model(model, args.input_path):
            all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
