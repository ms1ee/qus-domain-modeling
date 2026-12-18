"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py --model ALGORITHM [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file for the chosen algorithm is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM  decomposition algorithm: LU, QR, HR, GR, URV (required)\n"
    "  --input  FILE_PATH  matrix data file (optional; default data file is used if omitted)"
)

# Registry: algorithm name -> (function, labels for the returned factors in order).
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        description="Matrix Decomposition Toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        metavar="ALGORITHM",
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        metavar="FILE_PATH",
        default=None,
        help="path to the matrix data file (TXT)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")

    model = args.model.upper()
    if model not in ALGORITHMS:
        parser.error(
            f"unsupported algorithm '{args.model}'; choose from LU, QR, HR, GR, URV"
        )

    path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]
    try:
        factors = func(A)
    except (ValueError, FloatingPointError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical/linear algebra failures
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Input matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()

    for label, matrix in zip(labels, factors):
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
