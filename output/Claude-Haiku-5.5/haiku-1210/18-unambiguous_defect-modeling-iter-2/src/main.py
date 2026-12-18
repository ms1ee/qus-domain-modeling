"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from service.decomposition_service import DecompositionService  # noqa: E402
from utils.auxiliary import print_array  # noqa: E402
from utils.matrixFromFile import load_array  # noqa: E402
from utils.storage_config import DefaultStorageConfig  # noqa: E402

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR or URV (required)\n"
    "  --input FILE_PATH   TXT file with matrix values separated by spaces, tabs,\n"
    "                      commas or semicolons; '#' lines and blank lines are ignored\n"
    f"                      (default: {DefaultStorageConfig().default_path})"
)


class _CommandLineParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _CommandLineParser(prog="main.py", usage=USAGE, add_help=True,
                                description="Matrix decomposition toolkit.")
    parser.add_argument("--model", type=str, default=None,
                        help="decomposition algorithm: LU, QR, HR, GR, URV")
    parser.add_argument("--input", dest="input_path", type=str, default=None,
                        help="path to matrix data file")
    return parser


def _print_result(service, result):
    algorithm = service.get_algorithm(result.algorithm_code)
    for name, factor in zip(algorithm.factor_names, result.factors):
        print(f"{name} =")
        print_array(factor)
        print()
    print(f"Rank = {result.rank}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")

    service = DecompositionService()
    try:
        algorithm = service.get_algorithm(args.model)
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n{USAGE}\n")
        return 2

    input_path = args.input_path
    if input_path is None:
        input_path = DefaultStorageConfig().default_path

    try:
        matrix = load_array(input_path, algorithm.code)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    try:
        result = service.decompose(algorithm.code, matrix)
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:  # noqa: F821
        sys.stderr.write(f"Error: decomposition failed: {exc}\n")
        return 1

    _print_result(service, result)
    return 0


if __name__ == "__main__":
    try:
        import numpy as np  # noqa: F401
    except ImportError:
        sys.stderr.write("Error: numpy is required to run this program.\n")
        sys.exit(1)
    sys.exit(main())
