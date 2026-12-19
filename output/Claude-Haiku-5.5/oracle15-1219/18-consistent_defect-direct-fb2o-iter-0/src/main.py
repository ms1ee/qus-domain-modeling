"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If --input is omitted, the default data file for the chosen model is used.
"""

import argparse
import os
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


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: data file for the model)",
    )
    return parser


def _print_section(title):
    print(f"\n{title}")
    print("-" * len(title))


def run_decomposition(model, A):
    """Run the decomposition for `model` and print the results."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        _print_section("P (permutation)")
        print_array(P)
        _print_section("L")
        print_array(L)
        _print_section("U")
        print_array(U)
    elif model in ("QR", "HR", "GR"):
        algorithms = {
            "QR": gram_schmidt,
            "HR": householder_reflection,
            "GR": givens_rotation,
        }
        Q, R = algorithms[model](A)
        _print_section("Q")
        print_array(Q)
        _print_section("R")
        print_array(R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        _print_section("U")
        print_array(U)
        _print_section("R")
        print_array(R)
        _print_section("V")
        print_array(V)
    else:
        raise ValueError(f"unsupported model: {model}")


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage/error for invalid parameters.
        return exc.code if isinstance(exc.code, int) else 2

    model = args.model
    input_path = args.input_path
    if input_path is None:
        input_path = default_data_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: '{input_path}'", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file '{input_path}' is not a valid text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")

    _print_section("Input matrix A (full precision)")
    print_array_full(A)

    try:
        run_decomposition(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    _print_section("Rank")
    print(f"rank(A) = {rank_of_matrix(A)}")
    print(f"rank(A) (full precision) = {np.linalg.matrix_rank(A)!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
