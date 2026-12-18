"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the toolkit's default data file.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Each algorithm: (function, output labels in return order)
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(self.format_usage())
        self.exit(2, f"{self.prog}: error: {message}\n"
                     f"Run '{self.prog} --help' for usage instructions.\n")


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit: LU, QR, HR, GR, URV.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        default="LU",
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: LU",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to matrix data file (TXT); default: toolkit default data file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path if args.input_path is not None else default_data_path()
    model_name = args.model

    try:
        A = load_array(input_path, model_name)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model_name]
    try:
        results = func(A)
    except (np.linalg.LinAlgError, ValueError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model_name}")
    print(f"Input file: {input_path}")
    print("Matrix A:")
    print_array(A)
    print()

    for label, value in zip(labels, results):
        print(f"{label}:")
        print_array(value)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
