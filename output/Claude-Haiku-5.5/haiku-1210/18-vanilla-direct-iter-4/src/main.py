"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py --model {LU,QR,HR,GR,URV} [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def run_decomposition(model, A):
    """Run the decomposition named by model; return a list of (label, matrix)."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P", P), ("L", L), ("U", U)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"Unknown model '{model}'.")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        required=True,
        choices=list(VALID_MODELS),
        metavar="ALGORITHM",
        help="Decomposition algorithm: LU, QR (Gram-Schmidt), HR (Householder), "
             "GR (Givens), URV.",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="Path to a whitespace-separated TXT matrix file "
             "(default: %s)." % get_default_data_path(),
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input is not None else get_default_data_path()

    try:
        A = load_array(input_path, args.model)
        print(f"Model: {args.model}")
        print("Input matrix A:")
        print_array(A)
        print()

        for label, matrix in run_decomposition(args.model, A):
            print(f"{label} =")
            print_array(matrix)
            print()

        print(f"Rank of A: {rank_of_matrix(A)}")
    except (OSError, ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
