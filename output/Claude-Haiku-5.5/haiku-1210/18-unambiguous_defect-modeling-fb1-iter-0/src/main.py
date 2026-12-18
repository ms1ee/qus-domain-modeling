"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the configured default data file.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_data_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR, URV (default: LU)
                      LU  - LU decomposition with partial pivoting (P*A = L*U)
                      QR  - QR decomposition based on Gram-Schmidt (A = Q*R)
                      HR  - Orthogonal reduction based on Householder reflections (A = Q*R)
                      GR  - Orthogonal reduction based on Givens rotations (A = Q*R)
                      URV - URV decomposition (A = U*R*V^T)
  --input FILE_PATH   Matrix data file (TXT; values separated by commas or whitespace;
                      lines starting with '#' are comments). Defaults to the
                      default data file.
"""

# Registry of algorithms: name -> (description, function, output labels)
ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization, ("L", "U", "P")),
    "QR": ("QR decomposition based on Gram-Schmidt", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction based on Householder reduction", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction based on Givens reduction", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage text on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n\n{USAGE}")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(add_help=True, usage=argparse.SUPPRESS, description="Matrix decomposition toolkit")
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=list(ALGORITHMS.keys()),
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the chosen decomposition, and print the results."""
    if input_path is None:
        input_path = get_default_data_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading input file: {input_path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: {input_path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file {input_path}: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {input_path}: {exc}", file=sys.stderr)
        return 1

    description, func, labels = ALGORITHMS[model]
    print(f"Algorithm: {model} ({description})")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")

    try:
        factors = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, factor in zip(labels, factors):
        print(f"{label}:")
        print_array(factor)
        print()

    print(f"Rank: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
