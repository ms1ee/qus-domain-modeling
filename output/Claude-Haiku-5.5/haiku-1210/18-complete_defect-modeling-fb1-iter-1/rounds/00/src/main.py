"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.config import (
    DEFAULT_DATA_PATH,
    DEFAULT_MODEL,
    SUPPORTED_MODELS,
    DataStorageConfig,
)
from utils.matrixFromFile import load_array


USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: {LU, QR, HR, GR, URV} (default: LU)\n"
    "  --input  path to a TXT matrix file (default: data/matrix.txt)\n"
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE_TEXT)
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=DEFAULT_MODEL,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to matrix data file",
    )
    return parser


def _print_labelled_matrix(label, matrix):
    print(f"{label}:")
    print_array(matrix)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    config = DataStorageConfig()
    input_path = args.input_path if args.input_path else config.defaultDataPath
    if args.input_path is None and input_path == DEFAULT_DATA_PATH and not os.path.isfile(input_path):
        sys.stderr.write(
            f"Error: no --input given and default data file not found: {input_path}\n"
        )
        sys.stderr.write(USAGE_TEXT)
        return 1

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        sys.stderr.write(f"Error: matrix file not found: {input_path}\n")
        sys.stderr.write("Please check the path and provide a valid file with --input.\n")
        return 1
    except IsADirectoryError:
        sys.stderr.write(f"Error: path is a directory, not a file: {input_path}\n")
        return 1
    except PermissionError:
        sys.stderr.write(f"Error: permission denied reading file: {input_path}\n")
        return 1
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error: could not load matrix from {input_path}: {exc}\n")
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(args.model, A)
    except ValueError as exc:
        sys.stderr.write(f"Error: decomposition failed with {args.model}: {exc}\n")
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    _print_labelled_matrix("Input matrix A", A)

    for name, factor in zip(result.factorNames, result.factors):
        _print_labelled_matrix(f"Factor {name}", factor)

    print(f"Residual error: {result.residualError:.6e}")
    print(f"Verified: {'yes' if result.isVerified else 'no'}")
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
