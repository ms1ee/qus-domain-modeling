"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If --model is omitted, every
algorithm is run. If --input is omitted, the default data file in the
DataStore default directory is used.
"""

import argparse
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import numpy as np  # noqa: E402

from model.registry import AlgorithmRegistry  # noqa: E402
from utils.matrixFromFile import load_array, SUPPORTED_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.data_store import DataStore  # noqa: E402


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        epilog="ALGORITHM is one of: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: run all",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (TXT); default: DataStore default file",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    registry = AlgorithmRegistry()
    store = DataStore()

    try:
        input_path = store.resolve_input(args.input)
        A = load_array(input_path, args.model or "QR")
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1

    if args.model:
        try:
            algorithms = [registry.get(args.model)]
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print(f"Usage: {USAGE}", file=sys.stderr)
            return 2
    else:
        algorithms = registry.all()

    print(f"Input file: {input_path}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    status = 0
    for algorithm in algorithms:
        print(f"\n=== {algorithm.name}: {algorithm.description} ===")
        try:
            result = algorithm.run(A)
        except (ValueError, np.linalg.LinAlgError) as exc:
            print(f"Error: {algorithm.name} failed: {exc}", file=sys.stderr)
            status = 1
            continue
        for label, factor in result.factors:
            print(f"{label}:")
            print_array(factor)
    return status


if __name__ == "__main__":
    sys.exit(main())
