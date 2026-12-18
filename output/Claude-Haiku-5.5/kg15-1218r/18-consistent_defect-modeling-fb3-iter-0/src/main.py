"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV.
             If omitted, every supported algorithm is run.
    --input  Path to a matrix data file (space- or comma-separated values,
             optional '#' comment lines and blank lines).
"""

import argparse
import sys

from model.decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.data_manager import DataManager
from utils.matrixFromFile import load_array, SUPPORTED_MODELS


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n"
                     f"Usage: {USAGE}\n"
                     f"Supported algorithms: {', '.join(SUPPORTED_MODELS)}\n")


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: all",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file",
    )
    return parser


def run_decompositions(service, codes, input_path):
    """Run the requested algorithms and print the results."""
    for code in codes:
        matrix = load_array(input_path, code)
        result = service.decompose(code, matrix)
        algorithm = service.get_algorithm(code)

        print(f"=== {algorithm.name} ({code}) ===")
        for factor_name, factor in result.factors.items():
            print(f"{factor_name}:")
            print_array(factor)
            print()
        print(f"Rank of input matrix: {result.rank}")
        print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.input:
        print("Error: --input FILE_PATH is required.", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    service = DecompositionService()
    codes = [args.model] if args.model else list(service.supportedAlgorithmCodes)

    input_path = DataManager().resolve_path(args.input)

    try:
        run_decompositions(service, codes, input_path)
    except FileNotFoundError:
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: {args.input}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading file: {args.input}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: {args.input}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read input file '{args.input}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
