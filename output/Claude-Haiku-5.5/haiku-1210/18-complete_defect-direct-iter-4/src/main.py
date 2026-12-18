"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry mapping each model name to (decomposition function, output labels
# in the order the function returns them). Adding a new algorithm only
# requires a new entry here (and in VALID_MODELS), leaving the CLI unchanged.
DECOMPOSITIONS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=sorted(DECOMPOSITIONS.keys()),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to a matrix data file (TXT); defaults to the built-in data file",
    )
    return parser


def print_usage_help(parser):
    print(parser.format_usage().strip())
    print("Valid --model values: " + ", ".join(sorted(DECOMPOSITIONS.keys())))
    print("Run 'python main.py -h' for full help.")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print("Error: --model is required.", file=sys.stderr)
        print_usage_help(parser)
        return 1

    model = args.model
    if model not in DECOMPOSITIONS or model not in VALID_MODELS:
        print(f"Error: unsupported model '{args.model}'.", file=sys.stderr)
        print_usage_help(parser)
        return 1

    path = args.input_path if args.input_path is not None else default_input_path()

    try:
        A = load_array(path, model)
        func, labels = DECOMPOSITIONS[model]
        results = func(A)

        print(f"Model: {model}")
        print(f"Input: {path}")
        print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
        print_array(A)
        for label, matrix in zip(labels, results):
            print(f"{label} =")
            print_array(matrix)
        print(f"Rank of A = {rank_of_matrix(A)}")
    except FileNotFoundError:
        print(f"Error: input file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read input file '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
