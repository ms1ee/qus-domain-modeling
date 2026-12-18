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
from utils.matrixFromFile import load_array, get_default_data_path
from utils.auxiliary import print_array, rank_of_matrix


SUPPORTED_MODELS = ["LU", "QR", "HR", "GR", "URV"]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=SUPPORTED_MODELS,
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="path to the matrix data file (default: the model's default data file)",
    )
    return parser


def print_usage(parser, file=sys.stdout):
    file.write(parser.format_usage())
    file.write("Supported models: " + ", ".join(SUPPORTED_MODELS) + "\n")
    file.write("Run 'python main.py --help' for more information.\n")


def run_lu(A):
    L, U, P = LU_factorization(A)
    print("P (permutation):")
    print_array(P)
    print("L (lower triangular):")
    print_array(L)
    print("U (upper triangular):")
    print_array(U)


def _print_qr(Q, R):
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)


def run_qr(A):
    Q, R = gram_schmidt(A)
    _print_qr(Q, R)


def run_hr(A):
    Q, R = householder_reflection(A)
    _print_qr(Q, R)


def run_gr(A):
    Q, R = givens_rotation(A)
    _print_qr(Q, R)


def run_urv(A):
    U, R, V = URV_factorization(A)
    print("U:")
    print_array(U)
    print("R:")
    print_array(R)
    print("V:")
    print_array(V)


RUNNERS = {
    "LU": run_lu,
    "QR": run_qr,
    "HR": run_hr,
    "GR": run_gr,
    "URV": run_urv,
}


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed an error message; add usage instructions
        if exc.code not in (0, None):
            print_usage(parser, file=sys.stderr)
        raise

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print_usage(parser, file=sys.stderr)
        return 1

    input_path = args.input_path
    if input_path is None:
        input_path = get_default_data_path(args.model)

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{input_path}' is not a valid text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)

    try:
        RUNNERS[args.model](A)
    except ValueError as exc:
        print(f"Error: cannot apply {args.model} decomposition: {exc}", file=sys.stderr)
        return 1

    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
