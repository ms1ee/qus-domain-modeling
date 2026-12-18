"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM: LU, QR, HR, GR, URV (default: LU)
FILE_PATH: matrix data file (space- or comma-separated; '#' comment lines allowed)
           default: the configured default data path
"""

import argparse
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from service.decomposition_service import DecompositionService  # noqa: E402
from utils.matrixFromFile import load_array  # noqa: E402
from utils.auxiliary import (  # noqa: E402
    print_array,
    compute_rank_result,
    format_full_precision,
)
from utils.data_storage import DataStorageConfig  # noqa: E402

ALGORITHM_CHOICES = ["LU", "QR", "HR", "GR", "URV"]
DEFAULT_MODEL = "LU"

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input FILE_PATH   matrix data file, space-separated values (default: data storage path)\n"
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"error: {message}\n{USAGE}")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=ALGORITHM_CHOICES,
        default=DEFAULT_MODEL,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input",
        type=str,
        default=None,
        help="path to the matrix data file",
    )
    return parser


def _print_section(title, A):
    print(f"{title}:")
    print_array(A)


def run(model, input_path, storage=None):
    """Execute a decomposition and print the results. Returns an exit code."""
    storage = storage or DataStorageConfig()
    path = storage.resolve_input(input_path)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"error: file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"error: path is a directory, not a file: '{path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"error: permission denied reading file: '{path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"error: file is not valid text: '{path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: cannot read file '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.run(model, A)
    except ValueError as exc:
        print(f"error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithmName}")
    print(f"Input: {path}")
    _print_section("Matrix A", A)
    for factor_name, factor in result.factors.items():
        _print_section(factor_name, factor)
    print(f"Verified: {'yes' if result.isVerified else 'no'}")

    rank_result = compute_rank_result(A)
    print(f"Rank: {rank_result.rank}")
    print("Full precision output:")
    print("A:")
    print(rank_result.fullPrecisionOutput)
    for factor_name, factor in result.factors.items():
        print(f"{factor_name}:")
        print(format_full_precision(factor))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
