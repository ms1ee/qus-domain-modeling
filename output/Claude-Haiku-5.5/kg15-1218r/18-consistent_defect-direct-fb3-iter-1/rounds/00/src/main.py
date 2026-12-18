import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_DATA_FILE, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  matrix data file path (space- or comma-separated values,\n"
    "           '#' comment lines and blank lines are ignored)\n"
    f"  default input file: {DEFAULT_DATA_FILE}"
)


class _Parser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = _Parser(
        prog="python main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="matrix data file path",
    )
    return parser


def run_decomposition(model, A):
    """Run the selected decomposition and return a list of (label, array) pairs."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation)", P), ("L", L), ("U", U)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"unsupported model '{model}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE)
        print("error: --model is required (LU, QR, HR, GR, URV)")
        return 1

    input_path = args.input if args.input is not None else DEFAULT_DATA_FILE

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid text file: '{input_path}'", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Error: cannot read file '{input_path}': {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"Error: invalid matrix data in '{input_path}': {e}", file=sys.stderr)
        return 1

    try:
        results = run_decomposition(args.model, A)
    except ValueError as e:
        print(f"Error: {args.model} decomposition failed: {e}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print(f"Input file: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    print("Input matrix A (full precision):")
    print_array(A, precision=None)

    for label, M in results:
        print(f"{label}:")
        print_array(M)
    return 0


if __name__ == "__main__":
    sys.exit(main())
