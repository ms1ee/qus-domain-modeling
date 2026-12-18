"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path
from utils.auxiliary import print_array, print_array_full, rank_of_matrix


ALGORITHMS = ("LU", "QR", "HR", "GR", "URV")

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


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


RUNNERS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def run_algorithm(model, A):
    """Run the decomposition named by model and return a list of (label, matrix)."""
    if model not in RUNNERS:
        raise ValueError(f"unsupported model '{model}'; expected one of {', '.join(ALGORITHMS)}")
    return RUNNERS[model](A)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=None,
        choices=ALGORITHMS,
        help="decomposition algorithm (LU, QR, HR, GR, URV); runs all if omitted",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space- or comma-separated); defaults to the stored data file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input else default_data_path(args.model)

    try:
        A = load_array(input_path, args.model if args.model else "QR")
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    models = [args.model] if args.model else list(ALGORITHMS)
    status = 0

    for model in models:
        print(f"=== {model} decomposition ===")
        try:
            factors = run_algorithm(model, A)
        except ValueError as exc:
            print(f"Error: {model}: {exc}", file=sys.stderr)
            status = 1
            print()
            continue

        for label, M in factors:
            print(f"{label}:")
            print_array(M)

        print(f"Rank of A: {rank_of_matrix(A)}")
        print("Full precision:")
        for label, M in [("A", A)] + factors:
            print(f"{label}:")
            print_array_full(M)
        print()

    return status


if __name__ == "__main__":
    sys.exit(main())
