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
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH
from utils.auxiliary import print_array, rank_of_matrix


# Registry mapping algorithm name -> (function, output labels).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

DEFAULT_MODEL = "LU"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=DEFAULT_MODEL,
        choices=sorted(ALGORITHMS.keys()),
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_DATA_PATH,
        metavar="FILE_PATH",
        help="path to a TXT file containing the matrix "
             "(default: %(default)s)",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the decomposition and print the results.

    Returns a process exit code.
    """
    func, labels = ALGORITHMS[model]
    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}",
              file=sys.stderr)
        return 1

    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for label, matrix in zip(labels, results):
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
