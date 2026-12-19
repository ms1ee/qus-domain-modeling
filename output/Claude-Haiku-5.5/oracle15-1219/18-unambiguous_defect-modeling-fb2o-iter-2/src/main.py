"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV. If --model is omitted, all
algorithms are run. If --input is omitted, the default data path is used.
"""

import argparse
import sys

from config import DEFAULT_DATA_PATH, SUPPORTED_MODELS
from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import load_array


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="Decomposition algorithm: " + ", ".join(SUPPORTED_MODELS)
        + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help=f"Matrix data file (default: {DEFAULT_DATA_PATH})",
    )
    return parser


def print_usage_error(message):
    print(f"Error: {message}", file=sys.stderr)
    print(f"Usage: {USAGE}", file=sys.stderr)
    print(
        "Valid --model values: " + ", ".join(SUPPORTED_MODELS),
        file=sys.stderr,
    )


def run_algorithm(service, code, path, A_cache):
    """Load data for `code`, decompose and print the results."""
    A = load_array(path, code)
    name = service.algorithm_name(code)

    print(f"=== {name} [{code}] ===")
    factors = service.decompose(code, A)
    for factor_name, matrix in factors.items():
        print(f"{factor_name}:")
        print_array(matrix)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage for invalid parameters.
        return exc.code if isinstance(exc.code, int) else 2

    model = args.model.upper() if args.model is not None else None
    if model is not None and model not in SUPPORTED_MODELS:
        print_usage_error(f"unsupported algorithm '{args.model}'.")
        return 2

    input_path = args.input if args.input else DEFAULT_DATA_PATH
    service = DecompositionService(DEFAULT_DATA_PATH)
    codes = [model] if model is not None else service.available_algorithms()

    exit_code = 0
    for code in codes:
        try:
            run_algorithm(service, code, input_path, None)
        except (FileNotFoundError, IsADirectoryError, PermissionError, OSError) as exc:
            print(f"File error: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            if model is None:
                print(f"Skipping {code}: {exc}", file=sys.stderr)
                print()
                exit_code = 1
                continue
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # unexpected numerical or runtime failure
            print(f"Unexpected error during {code} decomposition: {exc}",
                  file=sys.stderr)
            return 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
