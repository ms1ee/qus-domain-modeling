"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU | QR | HR | GR | URV
    --input  path to a whitespace-separated TXT matrix file
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import (
    SUPPORTED_MODELS,
    get_default_data_path,
    load_array,
)


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM   one of: LU, QR, HR, GR, URV\n"
    "  --input  FILE_PATH   matrix data file (space-separated values,\n"
    "                       '#' comment lines and blank lines allowed)\n"
    "  If --input is omitted, the default data path is used:\n"
    "  " + get_default_data_path()
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n\n")
        sys.stderr.write(USAGE + "\n")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        required=True,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: %s)" % get_default_data_path(),
    )
    return parser


def print_result(result):
    print(f"Algorithm: {result.algorithm_code}")
    for name, matrix in result.factors:
        print(f"{name} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
        print()
    print(f"Rank: {result.rank}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    input_path = args.input if args.input else get_default_data_path()

    try:
        matrix = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading file: '{input_path}'",
              file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid UTF-8 text file: '{input_path}'",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}",
              file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, matrix)
    except (ValueError, KeyError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print_result(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
