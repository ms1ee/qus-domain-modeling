"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file for the chosen model is used.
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


USAGE = "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n" \
        "  ALGORITHM: LU, QR, HR, GR, URV\n" \
        "  FILE_PATH: matrix data file (space- or comma-separated values, '#' comments allowed)"

# Registry: model name -> (decomposition function, names of returned factors).
# New algorithms can be added here without changing the existing interface.
DECOMPOSERS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument("--model", type=str, default=None,
                        help="decomposition algorithm: LU, QR, HR, GR, URV")
    parser.add_argument("--input", type=str, default=None,
                        help="path to the matrix data file")
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        # argparse already printed its own message; normalise the exit code.
        print(USAGE, file=sys.stderr)
        return 2

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    model = args.model.strip().upper()
    if model not in DECOMPOSERS:
        print(f"Error: invalid algorithm '{args.model}'. "
              f"Choose one of: {', '.join(SUPPORTED_MODELS)}.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    path = args.input if args.input else default_path(model)

    try:
        A = load_array(path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    func, names = DECOMPOSERS[model]
    try:
        factors = func(A)
    except (ValueError, ArithmeticError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print("Matrix A:")
    print_array(A)
    for name, matrix in zip(names, factors):
        print(f"{name}:")
        print_array(matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
