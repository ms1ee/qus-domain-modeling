"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the default data file (src/data/matrix.txt).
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
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P", P), ("L", L), ("U", U)]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


# Registry of algorithms: adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        default="LU",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: %s)" % DEFAULT_DATA_PATH,
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    path = args.input if args.input else DEFAULT_DATA_PATH

    try:
        A = load_array(path, model)
    except OSError as e:
        reason = e.strerror if getattr(e, "strerror", None) else str(e)
        print("Error: cannot read matrix file '%s': %s" % (path, reason), file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        return 1
    except ValueError as e:
        print("Error: invalid matrix data in '%s': %s" % (path, e), file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[model](A)
    except (ValueError, np.linalg.LinAlgError) as e:
        print("Error: %s decomposition failed: %s" % (model, e), file=sys.stderr)
        return 1

    print("Algorithm: %s" % model)
    print("Input file: %s" % os.path.abspath(path))
    print("Input matrix A:")
    print_array(A)
    print()
    for label, matrix in results:
        print("%s:" % label)
        print_array(matrix)
        print()
    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
