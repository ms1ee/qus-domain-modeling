"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, VALID_MODELS, default_data_path
from utils.auxiliary import print_array, rank_of_matrix

# Registry: code -> (display name, algorithm function, output labels in return order).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization, ("L", "U", "P")),
    "QR": ("QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction (Householder)", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction (Givens)", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}

USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV
  --input FILE_PATH   Text file with the matrix. Values may be separated by
                      commas, semicolons, tabs or spaces. Lines starting with
                      '#' and blank lines are ignored. A bare file name is also
                      looked up in the default data directory:
                      {data}

Both --model and --input are required.
Example: python main.py --model LU --input matrix.txt
""".format(data=default_data_path())


class _UsageError(Exception):
    """Raised instead of exiting when command-line parsing fails."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def _build_parser():
    parser = _Parser(prog="main.py", add_help=False)
    parser.add_argument("--model", default=None)
    parser.add_argument("--input", default=None)
    parser.add_argument("-h", "--help", action="store_true")
    return parser


def _print_usage(stream=sys.stderr):
    print(USAGE_TEXT, file=stream)


def _print_result(name, A, labels):
    print(f"== {name} ==")
    for label, matrix in zip(labels, A):
        print(f"{label} =")
        print_array(matrix)
        print()


def main(argv=None):
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        print(f"Error: invalid arguments: {exc}", file=sys.stderr)
        _print_usage()
        return 2

    if args.help:
        _print_usage(sys.stdout)
        return 0

    if args.model is None or args.input is None:
        print("Error: both --model and --input are required.", file=sys.stderr)
        _print_usage()
        return 2

    code = args.model.strip().upper()
    if code not in ALGORITHMS:
        print(
            f"Error: unknown model '{args.model}'. Valid options: {', '.join(VALID_MODELS)}.",
            file=sys.stderr,
        )
        _print_usage()
        return 2

    try:
        A = load_array(args.input, code)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    name, algorithm, labels = ALGORITHMS[code]
    try:
        results = algorithm(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {name} failed: {exc}", file=sys.stderr)
        return 1

    if not isinstance(results, tuple):
        results = (results,)

    print(f"Input matrix ({A.shape[0]} x {A.shape[1]}) =")
    print_array(A)
    print()
    _print_result(name, results, labels)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
