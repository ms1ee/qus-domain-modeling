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
from utils.matrixFromFile import load_array, DataFileError, VALID_MODELS, default_data_path
from utils.auxiliary import print_array, rank_of_matrix


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str,
        choices=VALID_MODELS,
        default=None,
        help="decomposition algorithm: LU, QR (Gram-Schmidt), HR (Householder), "
             "GR (Givens), URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file (default: data/<MODEL>.csv)",
    )
    return parser


def _print_labeled(label, A):
    print("%s:" % label)
    print_array(A)


def run(model, A):
    """Run the selected decomposition and print the results."""
    print("Input matrix A (%dx%d):" % A.shape)
    print_array(A)
    print()

    if model == "LU":
        L, U, P = LU_factorization(A)
        _print_labeled("P (permutation)", P)
        print()
        _print_labeled("L", L)
        print()
        _print_labeled("U", U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        _print_labeled("Q", Q)
        print()
        _print_labeled("R", R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        _print_labeled("Q", Q)
        print()
        _print_labeled("R", R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        _print_labeled("Q", Q)
        print()
        _print_labeled("R", R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        _print_labeled("U", U)
        print()
        _print_labeled("R", R)
        print()
        _print_labeled("V", V)
    else:
        raise ValueError("unsupported model: %s" % model)

    print()
    print("Rank: %d" % rank_of_matrix(A))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print(
            "error: --model is required (choose from %s)" % ", ".join(VALID_MODELS),
            file=sys.stderr,
        )
        return 2

    input_path = args.input if args.input is not None else default_data_path(args.model)

    try:
        A = load_array(input_path, args.model)
    except DataFileError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1

    try:
        run(args.model, A)
    except (ValueError, np.linalg.LinAlgError) as e:
        print("error: decomposition failed: %s" % e, file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
