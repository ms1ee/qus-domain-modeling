"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file for the chosen model is used.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS, default_data_path
from utils.auxiliary import print_array, print_array_full, rank_of_matrix


USAGE_EXAMPLE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE_EXAMPLE,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (whitespace- or comma-separated, '#' comments allowed); "
             "defaults to the model's default data file",
    )
    return parser


def print_named(name, matrix):
    print(f"{name} =")
    print_array(matrix)
    print()


def run_model(model, A):
    if model == "LU":
        L, U, P = LU_factorization(A)
        print_named("L", L)
        print_named("U", U)
        print_named("P", P)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        print_named("Q", Q)
        print_named("R", R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        print_named("Q", Q)
        print_named("R", R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        print_named("Q", Q)
        print_named("R", R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        print_named("U", U)
        print_named("R", R)
        print_named("V", V)
    else:
        raise ValueError(f"unsupported model '{model}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error(f"--model is required (choose one of: {', '.join(SUPPORTED_MODELS)})")

    model = args.model

    try:
        A = load_array(args.input_path, model)
    except FileNotFoundError as exc:
        path = exc.filename if exc.filename else args.input_path
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: {args.input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading: {args.input_path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid text file: {args.input_path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file {args.input_path or default_data_path(model)}: {exc}",
              file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    try:
        rank = rank_of_matrix(A)
        print("Input matrix (full precision) =")
        print_array_full(A)
        print()
        print(f"Rank of input matrix = {rank}")
        print()
        run_model(model, A)
    except ValueError as exc:
        print(f"Error: cannot compute {model} decomposition: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
