"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (decomposition function, output labels).
# Adding a new algorithm only requires adding an entry here.
DECOMPOSERS = {
    "LU": (LU_factorization, ["L", "U", "P"]),
    "QR": (gram_schmidt, ["Q", "R"]),
    "HR": (householder_reflection, ["Q", "R"]),
    "GR": (givens_rotation, ["Q", "R"]),
    "URV": (URV_factorization, ["U", "R", "V"]),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit. Algorithms: LU, QR, HR, GR, URV.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=list(DECOMPOSERS.keys()),
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: LU",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to a space-separated TXT matrix file; "
             "default: the built-in data directory (matrix.txt)",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print the results.

    Returns a process exit code.
    """
    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    func, labels = DECOMPOSERS[model]
    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print("Input matrix A:")
    print_array(A)
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
    print(f"Rank: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    input_path = args.input if args.input is not None else default_input_path()
    return run(args.model, input_path)


if __name__ == "__main__":
    sys.exit(main())
