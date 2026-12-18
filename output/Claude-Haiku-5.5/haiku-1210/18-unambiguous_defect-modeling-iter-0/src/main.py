"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage (run from the src/ directory):
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.config import DEFAULT_DATA_DIR, DEFAULT_INPUT_FILE
from utils.matrixFromFile import SUPPORTED_MODELS, load_array, resolve_data_path

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "                     (optional, default: run all algorithms)\n"
    "  --input FILE_PATH  matrix data file (TXT, values separated by spaces,\n"
    "                     commas or semicolons; '#' starts a comment line)\n"
    f"                     (optional, default: {DEFAULT_DATA_DIR}/{DEFAULT_INPUT_FILE})"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _build_parser():
    parser = _UsageArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix TXT file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    service = DecompositionService()
    model = args.model
    codes = [model] if model else service.supported_algorithms

    try:
        path = resolve_data_path(args.input)
        A = load_array(path, model if model else "QR")
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    m, n = A.shape
    print(f"Input file: {path}")
    print(f"Input matrix ({m}x{n}):")
    print_array(A)
    print(f"Rank: {rank_of_matrix(A)}")

    all_ok = True
    for code in codes:
        algorithm = service.get_algorithm(code) if code in service.supported_algorithms else None
        title = algorithm.full_name if algorithm else code
        print(f"\n=== {code.upper()}: {title} ===")
        result = service.decompose(code, A)
        if not result.success:
            all_ok = False
            print(f"Error: {result.error_message}")
            continue
        for name, value in result.factors.items():
            rows, cols = value.shape
            print(f"{name} ({rows}x{cols}):")
            print_array(value)
            print()
        print(f"Reconstruction error (max |residual|): {result.residual_error:.3e}")

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
