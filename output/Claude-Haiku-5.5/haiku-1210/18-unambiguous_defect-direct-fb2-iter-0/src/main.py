"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, get_default_data_path, VALID_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

# Registry: model name -> (decomposition function, output labels in order).
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        epilog=f"Algorithms: {', '.join(VALID_MODELS)}. "
               f"If --input is omitted, the default data file is used: {get_default_data_path()}",
    )
    parser.add_argument(
        "--model",
        choices=VALID_MODELS,
        type=str.upper,
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (TXT)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE, file=sys.stderr)
        print("error: --model is required. Choose one of: "
              + ", ".join(VALID_MODELS), file=sys.stderr)
        return 1

    input_path = args.input if args.input else get_default_data_path()

    try:
        A = load_array(input_path, args.model)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[args.model]
    try:
        results = func(A)
    except ValueError as e:
        print(f"error: decomposition failed: {e}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {input_path}")
    print(f"Shape: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")
    print()
    print("Matrix A:")
    print_array(A)

    for label, matrix in zip(labels, results):
        print()
        print(f"{label}:")
        print_array(matrix)

    return 0


if __name__ == "__main__":
    sys.exit(main())
