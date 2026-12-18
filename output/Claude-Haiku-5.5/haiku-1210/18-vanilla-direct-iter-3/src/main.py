"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (optional; when omitted every
             algorithm that accepts the input matrix is run)
    --input  path to a whitespace-separated TXT matrix file (optional;
             defaults to the toolkit's default data file)
"""

import argparse
import os
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH
from utils.auxiliary import print_array, rank_of_matrix


MODELS = ["LU", "QR", "HR", "GR", "URV"]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit: LU, QR, HR, GR and URV.",
        usage="python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=MODELS,
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="path to the matrix data file (space-separated TXT)",
    )
    return parser


def run_model(model, path):
    """Load the matrix for `model`, run its decomposition and print results.

    Returns True on success, False on error (error message printed to stderr).
    """
    try:
        A = load_array(path, model)
    except ValueError as exc:
        print(f"Error [{model}]: {exc}", file=sys.stderr)
        return False

    try:
        if model == "LU":
            L, U, P = LU_factorization(A)
            print("=== LU decomposition (P @ A = L @ U) ===")
            print("A:")
            print_array(A)
            print("P:")
            print_array(P)
            print("L:")
            print_array(L)
            print("U:")
            print_array(U)
        elif model == "QR":
            Q, R = gram_schmidt(A)
            print("=== QR decomposition (Gram-Schmidt, A = Q @ R) ===")
            print("A:")
            print_array(A)
            print("Q:")
            print_array(Q)
            print("R:")
            print_array(R)
        elif model == "HR":
            Q, R = householder_reflection(A)
            print("=== QR decomposition (Householder Reduction, A = Q @ R) ===")
            print("A:")
            print_array(A)
            print("Q:")
            print_array(Q)
            print("R:")
            print_array(R)
        elif model == "GR":
            Q, R = givens_rotation(A)
            print("=== QR decomposition (Givens Reduction, A = Q @ R) ===")
            print("A:")
            print_array(A)
            print("Q:")
            print_array(Q)
            print("R:")
            print_array(R)
        elif model == "URV":
            U, R, V = URV_factorization(A)
            print("=== URV decomposition (A = U @ R @ V.T) ===")
            print("A:")
            print_array(A)
            print("U:")
            print_array(U)
            print("R:")
            print_array(R)
            print("V:")
            print_array(V)
        else:  # pragma: no cover - guarded by argparse choices
            print(f"Error: unknown model '{model}'", file=sys.stderr)
            return False
    except ValueError as exc:
        print(f"Error [{model}]: {exc}", file=sys.stderr)
        return False

    print(f"Rank of A: {rank_of_matrix(A)}")
    print()
    return True


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)  # prints usage and exits on invalid parameters

    path = args.input_path if args.input_path is not None else DEFAULT_DATA_PATH

    if not os.path.exists(path):
        print(f"Error: input file not found: '{path}'", file=sys.stderr)
        print("Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]",
              file=sys.stderr)
        return 1
    if os.path.isdir(path):
        print(f"Error: input path is a directory, not a file: '{path}'",
              file=sys.stderr)
        return 1

    models = [args.model] if args.model is not None else MODELS

    ok = True
    for model in models:
        if not run_model(model, path):
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
