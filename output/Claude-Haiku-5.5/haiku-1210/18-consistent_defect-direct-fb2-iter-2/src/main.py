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
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _print_full_precision(A):
    """Print a matrix with full floating-point precision (repr of each value)."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print(" ".join(repr(float(x) + 0.0) for x in row))


def _run_decomposition(model, A):
    """Run the requested decomposition and print the labelled results."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        print("P (permutation):")
        print_array(P)
        print("L:")
        print_array(L)
        print("U:")
        print_array(U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        print("U:")
        print_array(U)
        print("R:")
        print_array(R)
        print("V:")
        print_array(V)
    else:  # pragma: no cover - guarded by argparse choices
        raise ValueError(f"unknown model '{model}'")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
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
        dest="input_path",
        default=None,
        help="path to the matrix data file (TXT; space- or comma-separated)",
    )
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE)
        print("Error: --model is required. Choose one of: "
              + ", ".join(SUPPORTED_MODELS))
        return 1

    try:
        A = load_array(args.input_path, args.model)
    except FileNotFoundError as exc:
        print(f"Error: file not found: {exc.filename or args.input_path}")
        return 1
    except IsADirectoryError:
        print(f"Error: '{args.input_path}' is a directory, not a file.")
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{args.input_path}'.")
        return 1
    except UnicodeDecodeError:
        print(f"Error: '{args.input_path}' is not a valid text file.")
        return 1
    except OSError as exc:
        print(f"Error: could not read '{args.input_path}': {exc}")
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}")
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A (full precision):")
    _print_full_precision(A)
    print("Input matrix A:")
    print_array(A)

    try:
        rank = rank_of_matrix(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: could not compute rank: {exc}")
        return 1
    print(f"Rank: {rank!r}")

    try:
        _run_decomposition(args.model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
