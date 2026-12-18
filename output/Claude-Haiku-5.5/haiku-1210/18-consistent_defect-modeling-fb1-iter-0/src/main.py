"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python src/main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from model.decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.data_storage import DataStorageConfig
from utils.matrixFromFile import MatrixFileError, load_array

USAGE_TEXT = (
    "usage: python src/main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "\n"
    "options:\n"
    "  --model ALGORITHM    decomposition algorithm: LU, QR, HR, GR, URV (required)\n"
    "  --input FILE_PATH    matrix TXT file, whitespace-separated values\n"
    "                       (default: the default data path in utils/data_storage.py)\n"
)


class UsageError(Exception):
    """Raised for invalid command-line parameters."""


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _build_parser():
    parser = _UsageArgumentParser(add_help=True, prog="main.py")
    parser.add_argument("--model", default=None, metavar="ALGORITHM",
                        help="decomposition algorithm: LU, QR, HR, GR, URV")
    parser.add_argument("--input", default=None, metavar="FILE_PATH",
                        help="matrix data file path")
    return parser


def _print_result(service, result):
    algorithm = service.get_algorithm(result.algorithmCode)
    print(f"{algorithm.name} ({result.algorithmCode})")
    print()
    for name in algorithm.output_names:
        print(f"{name}:")
        print_array(result.matrices[name])
        print()
    print(f"Rank: {result.rank}")


def main(argv=None) -> int:
    parser = _build_parser()
    service = DecompositionService()
    try:
        args = parser.parse_args(argv)
        if args.model is None:
            raise UsageError("--model is required")
        if not service.is_supported(args.model):
            raise UsageError(
                f"unsupported algorithm '{args.model}'; expected one of "
                f"{', '.join(service.supportedAlgorithmCodes)}"
            )
        code = args.model.strip().upper()
    except UsageError as exc:
        print(USAGE_TEXT, file=sys.stderr)
        print(f"error: {exc}", file=sys.stderr)
        return 2

    input_path = args.input or DataStorageConfig().default_path()

    try:
        matrix = load_array(input_path, code)
    except (MatrixFileError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        result = service.decompose(code, matrix)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition with {code} failed: {exc}", file=sys.stderr)
        return 1

    _print_result(service, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
