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
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, print_array_full, rank_of_matrix


USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def run_algorithm(model, A):
    """Run the decomposition selected by `model`.

    Returns a list of (label, matrix) pairs in output order.
    """
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation)", P), ("L", L), ("U", U)]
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
    raise ValueError(f"unknown model '{model}'")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to matrix data file (space- or comma-separated values); "
             "defaults to the model's default data file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        print("Supported models: " + ", ".join(SUPPORTED_MODELS), file=sys.stderr)
        return 2

    model = args.model.strip().upper()
    if model not in SUPPORTED_MODELS:
        print(f"Error: invalid model '{args.model}'.", file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        print("Supported models: " + ", ".join(SUPPORTED_MODELS), file=sys.stderr)
        return 2

    path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{path}'.", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{path}'.", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{path}'.", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{path}' is not a valid text file.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read '{path}': {exc}.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}.", file=sys.stderr)
        return 1

    try:
        results = run_algorithm(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}.", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print()

    print("== Input matrix A ==")
    print_array(A)
    print()

    for label, M in results:
        print(f"== {label} ==")
        print_array(M)
        print()

    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    print()

    print("== Full precision output ==")
    print("A:")
    print_array_full(A)
    for label, M in results:
        print(f"{label}:")
        print_array_full(M)
    print(f"Rank of A: {rank}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
