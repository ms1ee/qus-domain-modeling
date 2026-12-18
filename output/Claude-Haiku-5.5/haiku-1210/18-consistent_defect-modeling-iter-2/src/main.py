"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV. If omitted, all algorithms run.
FILE_PATH defaults to the default matrix data path.
"""

import argparse
import sys

import numpy as np

from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import get_default_data_path, load_array

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser(service):
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit. Algorithms: "
        + ", ".join(service.algorithm_names()) + ".",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Decomposition algorithm: " + ", ".join(service.algorithm_names())
        + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to the matrix data file (space-separated values; default: "
        + get_default_data_path() + ")",
    )
    return parser


def print_matrix(label, matrix):
    print(f"{label}:")
    print_array(matrix)
    print()


def run_algorithm(service, name, path):
    A = load_array(path, name)
    print(f"=== {name} decomposition ===")
    for label, matrix in service.decompose(name, A):
        print_matrix(label, matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()


def main(argv=None):
    service = DecompositionService()
    parser = build_parser(service)
    args = parser.parse_args(argv)

    if args.model is not None and not service.has_algorithm(args.model):
        parser.error(
            f"invalid --model '{args.model}'. Choose from: "
            + ", ".join(service.algorithm_names())
        )

    path = args.input if args.input is not None else get_default_data_path()
    algorithms = [args.model.upper()] if args.model is not None else service.algorithm_names()

    try:
        if args.model is None:
            # Run every algorithm that accepts the data; report the ones that do not.
            ran_any = False
            for name in algorithms:
                try:
                    run_algorithm(service, name, path)
                    ran_any = True
                except ValueError as exc:
                    if "Unknown model" in str(exc):
                        raise
                    print(f"Skipping {name}: {exc}", file=sys.stderr)
                    print()
            if not ran_any:
                raise ValueError("no algorithm could be applied to the input matrix.")
        else:
            run_algorithm(service, algorithms[0], path)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
