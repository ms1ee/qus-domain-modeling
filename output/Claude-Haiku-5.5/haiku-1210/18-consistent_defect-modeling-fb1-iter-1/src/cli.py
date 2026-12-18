"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys

import numpy as np

from service import DecompositionService
from utils.matrixFromFile import load_array, MatrixFileError, SUPPORTED_MODELS
from utils.auxiliary import print_array, print_array_full, rank_of_matrix
from utils.data_storage import DataStorageConfig


DEFAULT_MODEL = "LU"
DEFAULT_INPUT_FILE = "matrix.csv"

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input FILE_PATH   matrix file; space-separated TXT, or comma-separated CSV\n"
    "                      when the extension is .csv (default: data/matrix.csv)"
)


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE_TEXT + "\n")
        sys.stderr.write("Error: " + message + "\n")
        sys.exit(2)


def _build_parser():
    parser = _UsageParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="path to the matrix data file",
    )
    return parser


def _print_result(result, A):
    print("Algorithm: " + result.algorithmName)
    print()
    for label, factor in zip(result.labels, result.factors):
        rows, cols = factor.shape
        print("{} ({} x {}):".format(label, rows, cols))
        print_array(factor)
        print()

    print("Rank of input matrix: {}".format(rank_of_matrix(A)))
    print()
    print("Full-precision factors:")
    for label, factor in zip(result.labels, result.factors):
        print(label + ":")
        print_array_full(factor)
        print()


def run(argv=None):
    """Run the CLI. Returns a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    model = str(args.model).upper()
    if model not in SUPPORTED_MODELS:
        parser.error(
            "unsupported algorithm '{}'; choose one of: {}".format(
                args.model, ", ".join(SUPPORTED_MODELS)
            )
        )

    if args.input is None:
        input_path = DataStorageConfig().resolve(DEFAULT_INPUT_FILE)
    else:
        input_path = args.input

    try:
        A = load_array(input_path, model)
    except MatrixFileError as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print("Error: {} failed: {}".format(model, exc), file=sys.stderr)
        return 1

    _print_result(result, A)
    return 0
