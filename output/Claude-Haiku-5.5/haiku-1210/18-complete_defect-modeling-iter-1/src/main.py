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
from utils.matrixFromFile import load_array, ALGORITHMS
from utils.auxiliary import print_array, rank_of_matrix

# Registry: algorithm code -> (decomposition function, factor names in result order).
# New algorithms can be added here without changing the CLI interface.
DECOMPOSITION_REGISTRY = {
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
        type=lambda s: s.upper(),
        choices=list(ALGORITHMS),
        default=DEFAULT_MODEL,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: the model's default data path)",
    )
    return parser


def run(model, input_path):
    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    func, names = DECOMPOSITION_REGISTRY[model]
    try:
        factors = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:  # noqa: F821 (np imported below)
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for name, matrix in zip(names, factors):
        print(f"{name}:")
        print_array(matrix)
    print(f"Rank: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input_path)


if __name__ == "__main__":
    sys.exit(main())
