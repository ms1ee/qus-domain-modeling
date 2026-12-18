"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, MatrixFileError, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix
from utils.paths import get_default_input_path


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"

# Registry: model name -> (decomposition function, output labels).
# New algorithms can be added here without changing the command-line interface.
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
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n"
                     f"Run 'python main.py --help' for more information.\n")


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.strip().upper(),
        choices=list(SUPPORTED_MODELS),
        default="LU",
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space-separated TXT); "
             "default: the data file in the default data directory",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    path = args.input if args.input is not None else get_default_input_path()

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: matrix file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: expected a file but got a directory: {path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {path}", file=sys.stderr)
        return 1
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read matrix file {path}: {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]

    print(f"Algorithm: {model}")
    print(f"Input file: {os.path.abspath(path)}")
    print(f"Input matrix ({A.shape[0]} x {A.shape[1]}):")
    print_array(A)
    print(f"Rank: {rank_of_matrix(A)}")

    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, mat in zip(labels, results):
        print()
        print(f"{label} ({mat.shape[0]} x {mat.shape[1]}):")
        print_array(mat)

    return 0


if __name__ == "__main__":
    sys.exit(main())
