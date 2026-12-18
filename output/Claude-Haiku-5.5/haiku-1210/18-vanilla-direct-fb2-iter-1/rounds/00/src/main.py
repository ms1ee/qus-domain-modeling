"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    load_array,
    SUPPORTED_MODELS,
    DEFAULT_DATA_FILE,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"

DEFAULT_MODEL = "LU"

# model name -> (decomposition function, labels of returned factors)
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=list(SUPPORTED_MODELS),
        default=DEFAULT_MODEL,
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=DEFAULT_DATA_FILE,
        help="path to a whitespace-separated TXT matrix file "
             "(default: %(default)s)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    model = args.model

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{args.input}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{args.input}': {exc}",
              file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]
    try:
        factors = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {args.input}")
    print(f"Shape of A: {A.shape[0]} x {A.shape[1]}")
    print()
    print("Matrix A:")
    print_array(A)
    print()

    for label, factor in zip(labels, factors):
        print(f"{label}:")
        print_array(factor)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
