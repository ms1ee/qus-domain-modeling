"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV. If --model is omitted, all
five decompositions are computed. If --input is omitted, the default
data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import (
    load_array,
    resolve_input_path,
    default_input_path,
)
from utils.auxiliary import print_array, rank_of_matrix


ALGORITHMS = ("LU", "QR", "HR", "GR", "URV")

ALGORITHM_TITLES = {
    "LU": "LU decomposition (P A = L U)",
    "QR": "QR decomposition based on Gram-Schmidt (A = Q R)",
    "HR": "Orthogonal reduction based on Householder Reduction (A = Q R)",
    "GR": "Orthogonal reduction based on Givens Reduction (A = Q R)",
    "URV": "URV decomposition (A = U R V^T)",
}


class UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid input."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n\n")
        self.print_usage(sys.stderr)
        sys.stderr.write(
            "\nRun 'python main.py -h' for more information.\n"
        )
        sys.exit(2)


def build_parser():
    parser = UsageParser(
        prog="main.py",
        description="Matrix Decomposition Toolkit: LU, QR, HR, GR and URV "
                    "decompositions of matrices read from a TXT file.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=ALGORITHMS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV "
             "(default: all of them)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix TXT file (space-separated values, "
             "'#' comment lines allowed); default: the bundled data file",
    )
    return parser


def run_algorithm(name, A):
    """Run the decomposition `name` on matrix A.

    Returns a list of (label, array) pairs in a fixed order.
    """
    if name == "LU":
        L, U, P = LU_factorization(A)
        return [("L", L), ("U", U), ("P", P)]
    if name == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if name == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if name == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if name == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"unknown model '{name}'")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.input:
        input_path = resolve_input_path(args.input)
    else:
        input_path = default_input_path()

    # Validate the file once up front to give a single clear error message.
    try:
        A_generic = load_array(input_path, "QR")
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Input file: {input_path}")
    print(f"Matrix shape: {A_generic.shape[0]} x {A_generic.shape[1]}")
    print(f"Matrix rank: {rank_of_matrix(A_generic)}")
    print()

    selected = [args.model] if args.model else list(ALGORITHMS)
    status = 0

    for name in selected:
        print(f"=== {name}: {ALGORITHM_TITLES[name]} ===")
        try:
            A = load_array(input_path, name)
            results = run_algorithm(name, A)
        except (FileNotFoundError, ValueError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            status = 1
            print()
            continue

        for label, array in results:
            print(f"{label}:")
            print_array(array)
            print()

    return status


if __name__ == "__main__":
    sys.exit(main())
