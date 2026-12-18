"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"
MODELS = ("LU", "QR", "HR", "GR", "URV")


def _decompose(model, A):
    """Run the selected decomposition and return a list of (label, matrix) pairs."""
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
    raise ValueError("unknown model: %s" % model)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=MODELS,
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file (space- or comma-separated)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        print("Available models: " + ", ".join(MODELS), file=sys.stderr)
        return 2

    input_path = args.input if args.input is not None else get_default_data_path()

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print("Error: input file not found: %s" % input_path, file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: input path is a directory, not a file: %s" % input_path, file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied reading file: %s" % input_path, file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print("Error: input file is not a valid text file: %s" % input_path, file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read input file %s: %s" % (input_path, exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in %s: %s" % (input_path, exc), file=sys.stderr)
        return 1

    try:
        results = _decompose(args.model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print("Error: %s decomposition failed: %s" % (args.model, exc), file=sys.stderr)
        return 1

    print("Model: %s" % args.model)
    print("Input: %s" % input_path)
    print("Input matrix A:")
    print_array(A)
    for label, matrix in results:
        print("%s:" % label)
        print_array(matrix)
    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
