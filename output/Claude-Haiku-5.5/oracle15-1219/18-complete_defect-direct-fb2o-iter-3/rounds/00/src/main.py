"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

from model import (
    LU_factorization,
    gram_schmidt,
    householder_reflection,
    givens_rotation,
    URV_factorization,
)
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

# Registry: model name -> (algorithm function, output labels in return order).
# New algorithms can be added here without changing the command-line interface.
DECOMPOSITIONS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

DESCRIPTIONS = {
    "LU": "LU decomposition (P @ A = L @ U)",
    "QR": "QR decomposition based on Gram-Schmidt (A = Q @ R)",
    "HR": "Orthogonal reduction based on Householder reflections (A = Q @ R)",
    "GR": "Orthogonal reduction based on Givens rotations (A = Q @ R)",
    "URV": "URV decomposition (A = U @ R @ V.T)",
}


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\nRun 'python main.py -h' for help.\n")


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        epilog="Algorithms: " + "; ".join(f"{k} - {v}" for k, v in DESCRIPTIONS.items()),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        required=True,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        metavar="FILE_PATH",
        default=None,
        help="matrix data file (default: %(default)s)" if False else
             "matrix data file (default: the toolkit's default data file)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    input_path = args.input if args.input is not None else default_data_path()

    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    func, labels = DECOMPOSITIONS[model]

    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model} - {DESCRIPTIONS[model]}")
    print(f"Input: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()

    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
