"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)
    --input  Path to a matrix data file (default: data file for the model in src/data/)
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


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"
DEFAULT_MODEL = "LU"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=DEFAULT_MODEL,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: data file for the chosen model)",
    )
    return parser


def run_decomposition(model, A):
    """Run the selected algorithm and return a list of (label, array) pairs."""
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
    raise ValueError(f"Unsupported model: {model}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)  # prints usage and exits on invalid parameters

    model = args.model
    input_path = args.input_path if args.input_path else default_data_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: matrix data file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: matrix data path is a directory: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading file: {input_path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: matrix data file is not a valid text file: {input_path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file {input_path}: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {input_path}: {exc}", file=sys.stderr)
        return 1

    try:
        results = run_decomposition(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {input_path}")
    print("Matrix A:")
    print_array(A)
    for label, M in results:
        print(f"{label}:")
        print_array(M)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
