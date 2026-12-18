"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU | QR | HR | GR | URV
    --input  path to a matrix data file (TXT, space-separated or CSV,
             '#' comment lines and blank lines are ignored).
             If omitted, the default file in the default data storage
             path is used.
"""

import argparse
import sys

from model.decomposition_service import DecompositionService
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_config import DataStorageConfig


USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file",
    )
    return parser


def print_usage_hint(stream=sys.stderr):
    print("Usage: " + USAGE, file=stream)
    print("Run 'python main.py -h' for details.", file=stream)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print("Error: the --model argument is required.", file=sys.stderr)
        print_usage_hint()
        return 2

    config = DataStorageConfig()
    input_path = args.input_path if args.input_path else config.default_file_path()

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: '{input_path}' is a directory, not a matrix file.", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'.", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Error: could not read matrix data: {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(args.model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print_usage_hint()
        return 2

    print(f"Algorithm: {result.algorithmName}")
    print(f"Input file: {input_path}")
    print("Input matrix A:")
    print_array(A)

    for label, factor in zip(result.factorNames, result.factors):
        print(f"{label}:")
        print_array(factor)

    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
