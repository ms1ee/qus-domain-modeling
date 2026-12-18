"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the toolkit's default data file (src/data/matrix.txt).
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def _reconstruct_lu(result):
    # Factors satisfy P @ A = L @ U, so A = P.T @ L @ U.
    L, U, P = result
    return P.T @ L @ U


def _reconstruct_qr(result):
    Q, R = result
    return Q @ R


def _reconstruct_urv(result):
    U, R, V = result
    return U @ R @ V.T


# Registry: model name -> (decomposition function, factor labels, reconstruction function)
# To add a new algorithm, register it here; existing entries remain unchanged.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P"), _reconstruct_lu),
    "QR": (gram_schmidt, ("Q", "R"), _reconstruct_qr),
    "HR": (householder_reflection, ("Q", "R"), _reconstruct_qr),
    "GR": (givens_rotation, ("Q", "R"), _reconstruct_qr),
    "URV": (URV_factorization, ("U", "R", "V"), _reconstruct_urv),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=sorted(ALGORITHMS.keys()),
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to a TXT file containing the matrix "
             "(default: %s)" % default_data_path(),
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    if model not in ALGORITHMS or model not in SUPPORTED_MODELS:
        parser.print_usage(sys.stderr)
        print("Error: unsupported model '%s'. Choose from: %s"
              % (args.model, ", ".join(sorted(ALGORITHMS.keys()))), file=sys.stderr)
        return 1

    path = args.input if args.input else default_data_path()

    try:
        A = load_array(path, model)
    except ValueError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        print("Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]", file=sys.stderr)
        return 1

    decompose, labels, reconstruct = ALGORITHMS[model]

    try:
        result = decompose(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print("Error: decomposition with %s failed: %s" % (model, exc), file=sys.stderr)
        return 1

    print("Algorithm: %s" % model)
    print("Input file: %s" % path)
    print("Input matrix A:")
    print_array(A)
    print()

    for label, factor in zip(labels, result):
        print("%s:" % label)
        print_array(factor)
        print()

    print("Rank of A: %d" % rank_of_matrix(A))
    error = np.linalg.norm(A - reconstruct(result))
    print("Reconstruction error (Frobenius norm): %.3e" % error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
