"""Command-line entry point of the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If --model is omitted, every
algorithm is run on the input matrix. If --input is omitted, the default
data file (src/data/matrix.txt) is used.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, MatrixFileError, DEFAULT_DATA_FILE
from utils.auxiliary import print_array, rank_of_matrix


# Registry of algorithms: model name -> (description, function, output names).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": ("LU decomposition (partial pivoting)", LU_factorization, ("L", "U", "P")),
    "QR": ("QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction (Householder)", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction (Givens)", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        epilog="ALGORITHM is one of: " + ", ".join(ALGORITHMS)
        + ". Without --model all algorithms are run. "
        + "Without --input the default data file is used: " + DEFAULT_DATA_FILE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (TXT)",
    )
    return parser


def reconstruction_error(model, A, factors):
    """Return the maximum absolute residual of the decomposition."""
    if model == "LU":
        L, U, P = factors
        return float(np.max(np.abs(P @ A - L @ U)))
    if model == "URV":
        U, R, V = factors
        return float(np.max(np.abs(U @ R @ V.T - A)))
    Q, R = factors
    return float(np.max(np.abs(Q @ R - A)))


def run_model(model, input_path):
    """Run one algorithm. Returns 0 on success, 1 on error."""
    description, func, names = ALGORITHMS[model]
    print(f"=== {model}: {description} ===")

    try:
        A = load_array(input_path, model)
    except (MatrixFileError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("Input matrix A =")
    print_array(A)
    print()

    try:
        factors = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    for name, matrix in zip(names, factors):
        print(f"{name} =")
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    print(f"Reconstruction error: {reconstruction_error(model, A, factors):.2e}")
    print()
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    models = [args.model] if args.model else list(ALGORITHMS)

    status = 0
    for model in models:
        status |= run_model(model, args.input_path)
    return status


if __name__ == "__main__":
    sys.exit(main())
