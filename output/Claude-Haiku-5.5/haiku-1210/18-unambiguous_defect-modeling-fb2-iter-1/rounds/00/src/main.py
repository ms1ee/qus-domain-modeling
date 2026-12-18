"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If omitted, all algorithms are run.
FILE_PATH defaults to <project>/data/matrix.txt.
"""

import argparse
import os
import sys

import numpy as np

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, SUPPORTED_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

PROJECT_ROOT = os.path.dirname(_SRC_DIR)
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DEFAULT_DATA_FILE = os.path.join(DEFAULT_DATA_DIR, "matrix.txt")

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _decompose_lu(A):
    L, U, P = LU_factorization(A)
    reconstructed = P.T @ L @ U
    return [("L", L), ("U", U), ("P", P)], reconstructed


def _decompose_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)], Q @ R


def _decompose_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)], Q @ R


def _decompose_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)], Q @ R


def _decompose_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)], U @ R @ V.T


# Registry of decomposition algorithms: code -> (name, runner).
# New algorithms can be added here without changing the CLI interface.
DECOMPOSITION_REGISTRY = {
    "LU": ("LU decomposition", _decompose_lu),
    "QR": ("QR decomposition (Gram-Schmidt)", _decompose_qr),
    "HR": ("Orthogonal reduction (Householder)", _decompose_hr),
    "GR": ("Orthogonal reduction (Givens)", _decompose_gr),
    "URV": ("URV decomposition", _decompose_urv),
}


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit.",
        usage=USAGE,
        add_help=True,
    )
    parser.add_argument("--model", default=None,
                        help="decomposition algorithm: " + ", ".join(SUPPORTED_MODELS))
    parser.add_argument("--input", default=None, dest="input_path",
                        help="path to matrix data file (default: data/matrix.txt)")
    return parser


def _print_usage_error(message):
    print(f"Error: {message}", file=sys.stderr)
    print(f"Usage: {USAGE}", file=sys.stderr)
    print("  --model ALGORITHM   one of: " + ", ".join(SUPPORTED_MODELS), file=sys.stderr)
    print("  --input FILE_PATH   matrix data file (TXT)", file=sys.stderr)


def run_algorithm(code, A):
    """Run one decomposition and print its factors, reconstruction error and rank info."""
    name, runner = DECOMPOSITION_REGISTRY[code]
    factors, reconstructed = runner(A)
    error = float(np.linalg.norm(reconstructed - A))

    print(f"=== {code}: {name} ===")
    for factor_name, matrix in factors:
        print(f"{factor_name} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
        print()
    print(f"Reconstruction error (Frobenius norm): {error:.6e}")
    print()
    return error


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed its message; normalise to usage exit code
        return 2 if exc.code not in (0, None) else 0

    model = args.model
    if model is not None:
        model = model.strip().upper()
        if model not in DECOMPOSITION_REGISTRY:
            _print_usage_error(f"unknown algorithm '{args.model}'.")
            return 2

    input_path = args.input_path if args.input_path else DEFAULT_DATA_FILE
    codes = [model] if model is not None else list(DECOMPOSITION_REGISTRY.keys())

    try:
        A = load_array(input_path, model if model is not None else "QR")
    except FileNotFoundError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except (IsADirectoryError, PermissionError, OSError) as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 1

    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]}x{A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")
    print()

    status = 0
    for code in codes:
        if code == "LU" and A.shape[0] != A.shape[1]:
            print(f"=== LU: skipped, matrix is not square ({A.shape[0]}x{A.shape[1]}) ===")
            print()
            if model is not None:
                status = 1
            continue
        try:
            run_algorithm(code, A)
        except ValueError as exc:
            print(f"Error in {code}: {exc}", file=sys.stderr)
            status = 1
        except np.linalg.LinAlgError as exc:
            print(f"Linear algebra error in {code}: {exc}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
