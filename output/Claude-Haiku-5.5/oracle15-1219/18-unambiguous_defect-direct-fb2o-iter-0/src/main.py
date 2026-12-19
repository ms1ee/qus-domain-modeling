"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (default: LU)
    --input  path to a matrix TXT file (default: src/data/matrix.txt)
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import (
    load_array,
    DEFAULT_MATRIX_FILE,
    SUPPORTED_MODELS,
)
from utils.auxiliary import print_array, rank_of_matrix


def _reconstruct_lu(A, factors):
    L, U, P = factors
    return P @ A, L @ U


def _reconstruct_qr(A, factors):
    Q, R = factors
    return A, Q @ R


def _reconstruct_urv(A, factors):
    U, R, V = factors
    return A, U @ R @ V.T


# Registry: model name -> (decomposition function, output labels,
#                          reconstruction helper, description)
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P"), _reconstruct_lu,
           "LU decomposition with partial pivoting (PA = LU)"),
    "QR": (gram_schmidt, ("Q", "R"), _reconstruct_qr,
           "QR decomposition based on Gram-Schmidt (A = QR)"),
    "HR": (householder_reflection, ("Q", "R"), _reconstruct_qr,
           "Orthogonal reduction based on Householder reflections (A = QR)"),
    "GR": (givens_rotation, ("Q", "R"), _reconstruct_qr,
           "Orthogonal reduction based on Givens rotations (A = QR)"),
    "URV": (URV_factorization, ("U", "R", "V"), _reconstruct_urv,
            "URV decomposition (A = U R V^T)"),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_MATRIX_FILE,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: %(default)s)",
    )
    return parser


def _print_labeled(label, matrix):
    print(f"{label} ({matrix.shape[0]} x {matrix.shape[1]}):")
    print_array(matrix)
    print()


def run(model, input_path):
    func, labels, reconstruct, description = ALGORITHMS[model]

    A = load_array(input_path, model)

    print(f"Model: {model} - {description}")
    print(f"Input: {input_path}")
    print()
    _print_labeled("Matrix A", A)

    factors = func(A)
    for label, matrix in zip(labels, factors):
        _print_labeled(f"Matrix {label}", matrix)

    lhs, rhs = reconstruct(A, factors)
    error = float(np.max(np.abs(lhs - rhs))) if lhs.size else 0.0
    print(f"Reconstruction max error: {error:.3e}")
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return run(args.model, args.input)
    except FileNotFoundError:
        print(f"Error: input file not found: '{args.input}'", file=sys.stderr)
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{args.input}'",
              file=sys.stderr)
    except PermissionError:
        print(f"Error: permission denied reading file: '{args.input}'",
              file=sys.stderr)
    except UnicodeDecodeError:
        print(f"Error: input file is not valid UTF-8 text: '{args.input}'",
              file=sys.stderr)
    except OSError as exc:
        print(f"Error: cannot read file '{args.input}': {exc}", file=sys.stderr)
    except ValueError as exc:
        print(f"Error: invalid matrix data or dimensions: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
