"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (optional; default: run all algorithms)
    --input  path to matrix TXT file (optional; default: data/matrix.txt)
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import (
    MatrixFileError,
    SUPPORTED_MODELS,
    StorageConfig,
    load_array,
)

USAGE_HINT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model  one of: {', '.join(SUPPORTED_MODELS)} (default: all)\n"
    "  --input  path to a TXT matrix file (default: "
    f"{StorageConfig.get_default_data_path()})\n"
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n\n")
        sys.stderr.write(USAGE_HINT)
        sys.exit(2)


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
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to matrix data file",
    )
    return parser


def print_result(service, code, A):
    result = service.run(code, A)
    algorithm = service.get_algorithm(code)
    print(f"=== {algorithm.code}: {algorithm.name} ===")
    for name, value in result.factors.items():
        print(f"{name}:")
        print_array(value)
    print(f"Rank: {result.rank}")
    print(f"Residual error: {result.residualError:.6e}")
    print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path or StorageConfig.get_default_data_path()

    try:
        A = load_array(input_path, args.model)
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.stderr.write(USAGE_HINT)
        return 2

    service = DecompositionService()
    codes = [args.model] if args.model else service.available_codes()

    status = 0
    for code in codes:
        try:
            print_result(service, code, A)
        except (ValueError, ArithmeticError) as exc:
            print(f"Error: algorithm {code} failed: {exc}", file=sys.stderr)
            status = 1
        except Exception as exc:  # numerical linear-algebra failures
            print(f"Error: algorithm {code} failed: {exc}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
