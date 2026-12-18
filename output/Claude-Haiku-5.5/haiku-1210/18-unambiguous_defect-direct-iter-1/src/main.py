"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --model is omitted, all algorithms are run.
If --input is omitted, the default data file is used.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_input_path
from utils.auxiliary import print_array, rank_of_matrix


# Registry of algorithms: name -> (function, output labels).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE_LINE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"

USAGE_HELP = """\
usage: {usage}

Matrix decomposition toolkit.

options:
  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV
                      (default: run all algorithms)
  --input FILE_PATH   TXT file with matrix values (comma or whitespace
                      separated; lines starting with '#' are comments;
                      blank lines are ignored)
                      (default: src/data/matrix.txt)
""".format(usage=USAGE_LINE)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE_LINE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR, URV (default: all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to matrix data file (default: src/data/matrix.txt)",
    )
    return parser


def run_decompositions(A, models):
    """Run the requested algorithms on A and print the results.

    Returns 0 if all algorithms succeeded, otherwise 1.
    """
    status = 0
    for name in models:
        func, labels = ALGORITHMS[name]
        print()
        print(f"[{name}] decomposition")
        try:
            results = func(A)
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            print(f"Error: {name} decomposition failed: {exc}", file=sys.stderr)
            status = 1
            continue
        for label, matrix in zip(labels, results):
            print(f"{label}:")
            print_array(matrix)
    return status


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input else get_default_input_path()
    models = [args.model] if args.model else list(ALGORITHMS.keys())

    try:
        A = load_array(input_path, models[0])
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE_HELP, file=sys.stderr)
        return 1

    print(f"Input file: {input_path}")
    print(f"Matrix A ({A.shape[0]} x {A.shape[1]}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    status = run_decompositions(A, models)
    return status


if __name__ == "__main__":
    sys.exit(main())
