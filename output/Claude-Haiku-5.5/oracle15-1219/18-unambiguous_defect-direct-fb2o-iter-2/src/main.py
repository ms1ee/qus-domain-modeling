"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

# Registry: model name -> (decomposition function, output labels)
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        epilog="Algorithms: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        required=True,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: %(default)s)" if False else
             "matrix data file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    path = args.input if args.input else get_default_data_path()
    func, labels = ALGORITHMS[model]

    try:
        A = load_array(path, model)
    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"Error: could not read matrix data: {e}", file=sys.stderr)
        return 1

    try:
        results = func(A)
    except (ValueError, ArithmeticError) as e:
        print(f"Error: decomposition failed: {e}", file=sys.stderr)
        return 1

    m, n = A.shape
    print(f"Algorithm: {model}")
    print(f"Input: {path}")
    print(f"Matrix size: {m} x {n}")
    print()
    for label, matrix in zip(labels, results):
        print(f"{label} =")
        print_array(matrix)
        print()
    print(f"rank(A) = {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
