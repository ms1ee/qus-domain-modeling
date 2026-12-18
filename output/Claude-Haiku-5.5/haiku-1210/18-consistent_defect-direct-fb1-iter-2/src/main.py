"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --model is omitted, every algorithm is run on the input matrix.
If --input is omitted, the default data file in the default data directory is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, DEFAULT_INPUT_FILE
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (decomposition function, output labels in return order).
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix Decomposition Toolkit: LU, QR, HR, GR and URV decompositions.",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: run all)",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="path to the matrix data file (space- or comma-separated; '#' starts a comment)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage/error information
        return exc.code if isinstance(exc.code, int) else 2

    input_path = args.input if args.input else default_data_path(DEFAULT_INPUT_FILE)
    models = [args.model] if args.model else list(ALGORITHMS.keys())
    # When no model is given, load with the most permissive shape rule (URV).
    load_model = args.model if args.model else "URV"

    try:
        A = load_array(input_path, load_model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    status = 0
    for name in models:
        func, labels = ALGORITHMS[name]
        print(f"\n[{name}]")
        try:
            results = func(A)
        except ValueError as exc:
            print(f"Error: {name} decomposition failed: {exc}")
            status = 1
            continue
        for label, matrix in zip(labels, results):
            print(f"{label}:")
            print_array(matrix)
    return status


if __name__ == "__main__":
    sys.exit(main())
