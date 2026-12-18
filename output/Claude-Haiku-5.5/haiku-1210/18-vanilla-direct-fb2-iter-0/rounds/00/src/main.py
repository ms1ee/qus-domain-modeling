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
from utils.matrixFromFile import load_array, get_default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="LU",
        choices=SUPPORTED_MODELS,
        help="Decomposition algorithm: LU, QR, HR, GR or URV (default: LU).",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="Path to a whitespace-separated TXT matrix file "
             "(default: the default data file).",
    )
    return parser


def run_decomposition(model, A):
    """Run the selected decomposition and print its results."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        print("P =")
        print_array(P)
        print("L =")
        print_array(L)
        print("U =")
        print_array(U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        print("Q =")
        print_array(Q)
        print("R =")
        print_array(R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        print("Q =")
        print_array(Q)
        print("R =")
        print_array(R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        print("Q =")
        print_array(Q)
        print("R =")
        print_array(R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        print("U =")
        print_array(U)
        print("R =")
        print_array(R)
        print("V =")
        print_array(V)
    else:
        raise ValueError("Unknown model: {}".format(model))


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage/error information for invalid parameters.
        return exc.code if isinstance(exc.code, int) else 2

    input_path = args.input if args.input is not None else get_default_path()

    try:
        A = load_array(input_path, args.model)
    except (OSError, ValueError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1

    print("Algorithm: {}".format(args.model))
    print("Input file: {}".format(input_path))
    print("Input matrix A =")
    print_array(A)
    print("Rank of A: {}".format(rank_of_matrix(A)))

    try:
        run_decomposition(args.model, A)
    except (ValueError, ZeroDivisionError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
