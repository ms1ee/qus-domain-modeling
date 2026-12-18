"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If --input is omitted, the default data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path
from utils.auxiliary import print_array, rank_of_matrix


# Maps algorithm name -> (function, output labels in return order)
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=list(ALGORITHMS.keys()),
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to a space-separated TXT matrix file "
             "(default: the default data file)",
    )
    return parser


def run(model: str, input_path: str) -> int:
    """Load the matrix, run the chosen decomposition and print results."""
    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading: {input_path}", file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error: cannot read input file {input_path}: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {input_path}: {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]

    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input file: {input_path}")
    print("Matrix A:")
    print_array(A)

    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    input_path = args.input_path if args.input_path else default_input_path()
    return run(args.model, input_path)


if __name__ == "__main__":
    sys.exit(main())
