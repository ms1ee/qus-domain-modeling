"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the project's default data file (src/data/matrix.txt).
"""

import argparse
import sys

import numpy as np  # noqa: F401  (ensures numpy is available early)

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, get_default_input_path
from utils.auxiliary import print_array, rank_of_matrix


# Registry: algorithm name -> (decomposition function, labels of returned matrices).
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

DEFAULT_MODEL = "LU"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit: LU, QR, HR, GR, URV.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help="decomposition algorithm: " + ", ".join(ALGORITHMS.keys())
             + f" (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        dest="input_path",
        metavar="FILE_PATH",
        help="path to the matrix data TXT file (default: %s)" % get_default_input_path(),
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the decomposition and print the results.

    Returns the process exit code (0 on success, 1 on error).
    """
    try:
        A = load_array(input_path, model)
    except OSError as exc:
        print(f"Error: cannot read matrix file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]
    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print()
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = str(args.model).upper()
    if model not in ALGORITHMS:
        parser.error(
            f"invalid --model value '{args.model}'. "
            f"Choose from: {', '.join(ALGORITHMS.keys())}"
        )

    input_path = args.input_path if args.input_path is not None else get_default_input_path()
    return run(model, input_path)


if __name__ == "__main__":
    sys.exit(main())
