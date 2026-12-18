"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from decomposition_service import DecompositionService  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    MatrixFileError,
    get_default_input_path,
    load_array,
)

PROG_NAME = "main.py"


def _build_parser():
    parser = argparse.ArgumentParser(
        prog=PROG_NAME,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        epilog="Example: python main.py --model LU --input matrix.txt",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (TXT). Defaults to the default data file "
             "in the project data directory.",
    )
    return parser


def _print_usage(parser, supported, message=None, stream=None):
    stream = stream or sys.stderr
    parser.print_usage(stream)
    stream.write(
        f"Supported --model values: {', '.join(supported)}\n"
        f"Usage: python {PROG_NAME} [--model ALGORITHM] [--input FILE_PATH]\n"
    )
    if message:
        stream.write(f"Error: {message}\n")


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    service = DecompositionService()
    supported = service.supportedAlgorithmNames

    if args.model is None:
        _print_usage(parser, supported, "--model is required.")
        return 2

    model = args.model.strip().upper()
    if model not in supported:
        _print_usage(
            parser,
            supported,
            f"invalid algorithm '{args.model}'.",
        )
        return 2

    input_path = args.input if args.input else get_default_input_path()

    try:
        matrix = load_array(input_path, model)
    except MatrixFileError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    except ValueError as exc:
        _print_usage(parser, supported, str(exc))
        return 2

    try:
        result = service.decompose(model, matrix)
    except (ValueError, np.linalg.LinAlgError) as exc:
        sys.stderr.write(f"Error: decomposition failed with {model}: {exc}\n")
        return 1

    rows, cols = matrix.shape
    print(f"Algorithm: {result.algorithmName}")
    print(f"Input file: {input_path}")
    print(f"Input matrix size: {rows} x {cols}")
    print("Input matrix:")
    print_array(matrix)
    print()

    for label, factor in result.factors:
        print(f"{label} ({factor.shape[0]} x {factor.shape[1]}):")
        print_array(factor)
        print()

    print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
