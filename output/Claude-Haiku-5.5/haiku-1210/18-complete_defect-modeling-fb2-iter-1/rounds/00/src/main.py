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
from utils.matrixFromFile import load_array, DEFAULT_INPUT_NAME, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

# Registry: algorithm name -> (decomposition function, labels of returned factors).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

DEFAULT_MODEL = "LU"

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input FILE_PATH   TXT file containing the matrix (default: data/"
    + DEFAULT_INPUT_NAME
    + ")"
)


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{USAGE}\nError: {message}\n")
        raise SystemExit(2)


def build_parser():
    parser = _UsageArgumentParser(
        prog="main.py",
        add_help=True,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.strip().upper(),
        default=DEFAULT_MODEL,
        choices=list(SUPPORTED_MODELS),
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: LU",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        help="path to the matrix TXT file; default: data/" + DEFAULT_INPUT_NAME,
    )
    return parser


def _print_result(model, A, factors):
    labels = ALGORITHMS[model][1]
    print(f"Algorithm: {model}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for label, factor in zip(labels, factors):
        print(f"{label} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    print(f"Rank: {rank_of_matrix(A)}")


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print the results.

    Returns a process exit code.
    """
    try:
        A = load_array(input_path, model)
        func, _labels = ALGORITHMS[model]
        factors = func(A)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical failures and other unexpected errors
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    _print_result(model, A, factors)
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    input_path = args.input if args.input is not None else DEFAULT_INPUT_NAME
    return run(args.model, input_path)


if __name__ == "__main__":
    sys.exit(main())
