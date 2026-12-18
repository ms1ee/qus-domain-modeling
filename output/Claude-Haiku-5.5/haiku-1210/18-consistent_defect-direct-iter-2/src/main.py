"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: "
    + ", ".join(SUPPORTED_MODELS) + "\n"
    "  --input FILE_PATH   matrix data file (whitespace or comma separated;\n"
    "                      lines starting with '#' and blank lines are ignored)\n"
    "If --input is omitted, the default data file for the model is used."
)


def run_lu(A):
    L, U, P = LU_factorization(A)
    print("P (permutation):")
    print_array(P)
    print("L:")
    print_array(L)
    print("U:")
    print_array(U)


def run_qr(A):
    Q, R = gram_schmidt(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)


def run_hr(A):
    Q, R = householder_reflection(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)


def run_gr(A):
    Q, R = givens_rotation(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)


def run_urv(A):
    U, R, V = URV_factorization(A)
    print("U:")
    print_array(U)
    print("R:")
    print_array(R)
    print("V:")
    print_array(V)


ALGORITHMS = {
    "LU": run_lu,
    "QR": run_qr,
    "HR": run_hr,
    "GR": run_gr,
    "URV": run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        description="Matrix decomposition toolkit.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="decomposition algorithm: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to matrix data file (space or comma separated)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        # argparse already printed its own message; normalise exit code.
        print(USAGE, file=sys.stderr)
        return 2

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    model = args.model.strip().upper()
    if model not in SUPPORTED_MODELS:
        print(f"Error: invalid algorithm '{args.model}'.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    input_path = args.input if args.input is not None else default_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{input_path}'",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'",
              file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file '{input_path}' is not a valid text file",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}",
              file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix shape: {A.shape[0]}x{A.shape[1]}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    try:
        ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: cannot apply {model} decomposition: {exc}",
              file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
