"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import argparse  # noqa: E402

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    SUPPORTED_MODELS,
    default_data_path,
    load_array,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   matrix data file (TXT); optional, defaults to the\n"
    "                      default data file\n"
)

# Registry of algorithms. Adding a new algorithm only requires adding an
# entry here together with its output labels below.
DECOMPOSERS = {
    "LU": LU_factorization,
    "QR": gram_schmidt,
    "HR": householder_reflection,
    "GR": givens_rotation,
    "URV": URV_factorization,
}

# Output labels for each algorithm's returned tuple, in order.
OUTPUT_LABELS = {
    "LU": ("L", "U", "P"),
    "QR": ("Q", "R"),
    "HR": ("Q", "R"),
    "GR": ("Q", "R"),
    "URV": ("U", "R", "V"),
}


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid input."""

    def error(self, message):
        sys.stderr.write(USAGE)
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        add_help=True,
        description="Matrix decomposition toolkit.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print the results.

    Returns an exit code (0 on success, 1 on failure).
    """
    if input_path is None:
        input_path = default_data_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1
    except OSError as exc:
        sys.stderr.write(f"error: cannot read file '{input_path}': {exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"error: invalid matrix data: {exc}\n")
        return 1

    try:
        result = DECOMPOSERS[model](A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        sys.stderr.write(f"error: decomposition failed: {exc}\n")
        return 1

    if not isinstance(result, tuple):
        result = (result,)

    labels = OUTPUT_LABELS[model]
    print(f"Algorithm: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print()
    for label, matrix in zip(labels, result):
        print(f"{label}:")
        print_array(matrix)
        print()

    print(f"Rank: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")

    return run(args.model, args.input_path)


if __name__ == "__main__":
    sys.exit(main())
