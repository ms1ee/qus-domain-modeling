"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (decomposition function, output names in return order).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space- or comma-separated; '#' lines are comments). "
             "Defaults to the data storage path for the chosen model.",
    )
    return parser


def run(model, A):
    """Run the decomposition for the given model and print the results."""
    func, names = ALGORITHMS[model]
    results = func(A)
    for name, mat in zip(names, results):
        print(f"{name}:")
        print_array(mat)
    print(f"Rank: {rank_of_matrix(A)}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input else get_default_data_path(args.model)

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: '{input_path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    try:
        run(args.model, A)
    except ValueError as exc:
        print(f"Error: {args.model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
