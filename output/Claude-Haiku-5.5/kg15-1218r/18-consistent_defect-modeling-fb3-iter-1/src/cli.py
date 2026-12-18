"""Command-line interface for the matrix decomposition toolkit."""

import argparse
import os
import sys

import numpy as np

from decomposition_service import DecompositionService
from utils.auxiliary import format_array_full, print_array, rank_of_matrix
from utils.data_manager import DataManager
from utils.matrixFromFile import load_array

PROG_NAME = "main.py"


def build_parser(service):
    parser = argparse.ArgumentParser(
        prog=PROG_NAME,
        description="Matrix decomposition toolkit.",
        usage=f"python {PROG_NAME} [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=service.supported_algorithms,
        default=None,
        help="decomposition algorithm: " + ", ".join(service.supported_algorithms)
             + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (whitespace-separated, '#' comments allowed; "
             "default: data/matrix.txt in the storage directory)",
    )
    return parser


def run_decomposition(model_name, input_path, service):
    """Load the matrix for one algorithm and print its factors. Returns True on success."""
    try:
        A = load_array(input_path, model_name)
        result = service.decompose(model_name, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error [{model_name}]: {exc}", file=sys.stderr)
        return False

    print(f"=== {result.algorithm_name} decomposition ===")
    for name, factor in zip(result.factor_names, result.factors):
        print(f"{name}:")
        print_array(factor)
    print()
    return True


def main(argv=None):
    service = DecompositionService()
    parser = build_parser(service)
    args = parser.parse_args(argv)

    input_path = args.input
    if input_path is None:
        input_path = DataManager().default_file("matrix.txt")
    if not os.path.isabs(input_path):
        input_path = os.path.abspath(input_path)

    # Load once with an unconstrained model to report input and rank.
    try:
        A = load_array(input_path, "URV")
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: python {PROG_NAME} [--model ALGORITHM] [--input FILE_PATH]",
              file=sys.stderr)
        return 1

    print(f"Input file: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix (full precision):")
    print(format_array_full(A))
    print(f"Rank: {rank_of_matrix(A)}")
    print()

    models = [args.model] if args.model else service.supported_algorithms
    success = True
    for model_name in models:
        if not run_decomposition(model_name, input_path, service):
            success = False

    return 0 if success else 1
