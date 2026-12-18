"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (default: LU)
    --input  path to a TXT matrix file (default: <project>/data/matrix.txt)
"""

import argparse
import os
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (function, output labels in return order).
# New algorithms can be added here without changing the CLI interface.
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
        sys.stderr.write(self.format_usage())
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write(
            f"Run '{self.prog} --help' for more information.\n"
        )
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix TXT file (default: data/matrix.txt)",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print results.

    Returns a process exit code.
    """
    path = input_path if input_path else default_data_path()

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{path}'",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{path}'",
              file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not valid UTF-8 text: '{path}'",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input file: {path}")
    print(f"Input matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()

    func, labels = ALGORITHMS[model]
    try:
        result = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical or unexpected failure
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, matrix in zip(labels, result):
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
        print()

    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
