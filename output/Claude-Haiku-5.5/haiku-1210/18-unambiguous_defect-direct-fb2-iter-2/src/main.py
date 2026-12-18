"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file is used.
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
    MatrixFileError,
    default_input_path,
    load_array,
)
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def decompose(model, A):
    """Run the decomposition selected by model.

    Returns a list of (label, matrix) pairs to be printed in order.
    """
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation, P @ A = L @ U)", P),
                ("L", L),
                ("U", U)]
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
        return [("U", U), ("R", R), ("V (A = U @ R @ V.T)", V)]
    raise ValueError(f"unsupported model: {model}")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error(
            "--model is required; choose one of: " + ", ".join(SUPPORTED_MODELS)
            + "\nusage: " + USAGE
        )

    path = args.input if args.input else default_input_path()

    try:
        A = load_array(path, args.model)
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{path}': {exc.strerror or exc}", file=sys.stderr)
        return 1

    try:
        results = decompose(args.model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {args.model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print()
    print("Input matrix A:")
    print_array(A)
    print()
    for label, matrix in results:
        print(f"{label}:")
        print_array(matrix)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
