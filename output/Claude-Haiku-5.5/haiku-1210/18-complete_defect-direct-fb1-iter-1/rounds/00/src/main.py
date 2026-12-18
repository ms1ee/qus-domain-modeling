"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

# Ensure the src directory is importable when executed from any working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    load_array,
    default_path,
    MatrixFileError,
    SUPPORTED_MODELS,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   matrix data file (TXT); defaults to the data\n"
    "                      directory entry for the chosen algorithm\n"
)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file",
    )
    return parser


def run_decomposition(model, A):
    """Run the chosen decomposition and return an ordered list of (label, matrix)."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("L", L), ("U", U), ("P", P)]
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
    raise ValueError(f"unsupported algorithm '{model}'")


def main(argv=None):
    parser = build_parser()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed its own error message; ensure usage is shown.
        if exc.code not in (0, None):
            sys.stderr.write(USAGE)
        raise

    if args.model is None:
        sys.stderr.write("error: --model is required.\n")
        sys.stderr.write(USAGE)
        return 2

    model = args.model
    input_path = args.input if args.input is not None else default_path(model)

    try:
        A = load_array(input_path, model)
    except MatrixFileError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"error: invalid matrix data in '{input_path}': {exc}\n")
        return 1

    try:
        rank = rank_of_matrix(A)
        print(f"Algorithm: {model}")
        print(f"Input file: {input_path}")
        print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
        print(f"Rank of A: {rank}")
        results = run_decomposition(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        sys.stderr.write(f"error: decomposition failed: {exc}\n")
        return 1

    for label, matrix in results:
        print(f"{label}:")
        print_array(matrix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
