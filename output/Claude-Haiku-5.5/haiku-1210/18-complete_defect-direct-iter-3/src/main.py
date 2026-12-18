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
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "Usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"Error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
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
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (TXT)",
    )
    return parser


def decompose(model, A):
    """Run the requested decomposition. Returns a list of (label, matrix) pairs."""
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
    raise ValueError(f"unsupported model '{model}'")


def print_result(model, A, results):
    print(f"Algorithm: {model}")
    print(f"Input matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    for label, M in results:
        print(f"{label}:")
        print_array(np.asarray(M))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE)
        print("Error: --model is required (choose from LU, QR, HR, GR, URV)")
        return 1

    model = args.model
    try:
        path = args.input if args.input else default_data_path(model)
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: '{path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{path}': {exc.strerror or exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    try:
        results = decompose(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print_result(model, A, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
