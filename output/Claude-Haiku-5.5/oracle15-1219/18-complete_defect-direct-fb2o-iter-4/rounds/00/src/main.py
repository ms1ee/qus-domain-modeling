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
from utils.matrixFromFile import load_array, get_default_data_path, MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=MODELS,
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: data/matrix.txt)",
    )
    return parser


def _print_section(name, matrix):
    print(f"{name}:")
    print_array(matrix)
    print()


def run_decomposition(model, A):
    """Run the requested algorithm and print its factors and the rank of A."""
    print("Input matrix A:")
    print_array(A)
    print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()

    if model == "LU":
        L, U, P = LU_factorization(A)
        _print_section("P (permutation, P @ A = L @ U)", P)
        _print_section("L", L)
        _print_section("U", U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        _print_section("Q", Q)
        _print_section("R", R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        _print_section("Q", Q)
        _print_section("R", R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        _print_section("Q", Q)
        _print_section("R", R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        _print_section("U", U)
        _print_section("R", R)
        _print_section("V", V)
    else:
        raise ValueError(f"unsupported model '{model}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    path = args.input_path if args.input_path is not None else get_default_data_path()

    try:
        A = load_array(path, args.model)
    except FileNotFoundError:
        print(f"Error: data file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: data file is not a valid text file: '{path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read data file '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    try:
        run_decomposition(args.model, A)
    except ValueError as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
