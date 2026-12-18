"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (default: LU)
    --input  path to a whitespace-separated TXT matrix file
             (default: the toolkit's default data file)
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry of decomposition algorithms: name -> (function, output labels).
# Adding a new algorithm only requires adding an entry here (and to
# SUPPORTED_MODELS in utils/matrixFromFile.py).
DECOMPOSERS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=SUPPORTED_MODELS,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space-separated TXT; '#' lines are comments)",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print the results.

    Returns a process exit code (0 on success, 1 on error).
    """
    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {input_path}",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading input file: {input_path}",
              file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not valid text: {input_path}",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file {input_path}: {exc}",
              file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    func, labels = DECOMPOSERS[model]
    try:
        results = func(A)
    except (ValueError, ArithmeticError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print("Matrix A:")
    print_array(A)
    print()
    for label, mat in zip(labels, results):
        print(f"{label}:")
        print_array(mat)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input if args.input is not None else default_input_path()
    return run(args.model, input_path)


if __name__ == "__main__":
    sys.exit(main())
