"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_INPUT_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")
DEFAULT_MODEL = "LU"

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV "
    f"(default: {DEFAULT_MODEL})\n"
    f"  --input FILE_PATH   matrix data file (default: {DEFAULT_INPUT_FILE})"
)


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"error: {message}\n{USAGE}\n")
        sys.exit(2)


def _run_lu(A):
    L, U, P = LU_factorization(A)
    factors = [("P", P), ("L", L), ("U", U)]
    reconstructed = P.T @ L @ U
    return factors, reconstructed


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)], Q @ R


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)], Q @ R


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)], Q @ R


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)], U @ R @ V.T


# Registry of algorithms: new algorithms can be added without changing the CLI.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = _UsageArgumentParser(add_help=True, usage=USAGE)
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=DEFAULT_MODEL,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="matrix data file path",
    )
    return parser


def run(model, input_path):
    input_path = input_path or DEFAULT_INPUT_FILE
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"input file not found: {input_path}")

    A = load_array(input_path, model)
    algorithm = ALGORITHMS[model]
    factors, reconstructed = algorithm(A)

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Input matrix size: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank of A: {rank_of_matrix(A)}")
    for name, matrix in factors:
        print(f"{name} ({matrix.shape[0]} x {matrix.shape[1]}):")
        print_array(matrix)
    error = float(np.max(np.abs(reconstructed - A))) if A.size else 0.0
    print(f"Reconstruction error (max abs): {error:.4e}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return run(args.model, args.input_path)
    except FileNotFoundError as exc:
        sys.stderr.write(f"Error: {exc}\n")
    except IsADirectoryError as exc:
        sys.stderr.write(f"Error: {exc}\n")
    except PermissionError as exc:
        sys.stderr.write(f"Error: permission denied: {exc}\n")
    except UnicodeDecodeError as exc:
        sys.stderr.write(f"Error: input file is not a valid UTF-8 text file: {exc}\n")
    except OSError as exc:
        sys.stderr.write(f"Error: could not read input file: {exc}\n")
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
