"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If --input is omitted, the default data file in the data storage directory is used.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_INPUT_FILE, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit. Algorithms: LU, QR, HR, GR, URV.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix TXT file (default: %s)" % DEFAULT_INPUT_FILE,
    )
    return parser


def _report_reconstruction(name, expected, actual):
    err = np.max(np.abs(expected - actual)) if expected.size else 0.0
    print("Reconstruction error (%s): %.3e" % (name, err))


def _run_lu(A):
    L, U, P = LU_factorization(A)
    print("P (permutation):")
    print_array(P)
    print("L:")
    print_array(L)
    print("U:")
    print_array(U)
    _report_reconstruction("P@A - L@U", P @ A, L @ U)


def _run_qr(A):
    Q, R = gram_schmidt(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    _report_reconstruction("A - Q@R", A, Q @ R)


def _run_hr(A):
    Q, R = householder_reflection(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    _report_reconstruction("A - Q@R", A, Q @ R)


def _run_gr(A):
    Q, R = givens_rotation(A)
    print("Q:")
    print_array(Q)
    print("R:")
    print_array(R)
    _report_reconstruction("A - Q@R", A, Q @ R)


def _run_urv(A):
    U, R, V = URV_factorization(A)
    print("U:")
    print_array(U)
    print("R:")
    print_array(R)
    print("V:")
    print_array(V)
    _report_reconstruction("A - U@R@V.T", A, U @ R @ V.T)


RUNNERS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    model = str(args.model).strip().upper()
    if model not in VALID_MODELS:
        parser.error(
            "invalid model '%s'; choose from %s" % (args.model, ", ".join(VALID_MODELS))
        )

    input_path = args.input if args.input is not None else DEFAULT_INPUT_FILE

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print("Error: file not found: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read file '%s': %s" % (input_path, exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in '%s': %s" % (input_path, exc), file=sys.stderr)
        return 1

    print("Algorithm: %s" % model)
    print("Input file: %s" % input_path)
    print("Input matrix A (%d x %d):" % A.shape)
    print_array(A)

    try:
        RUNNERS[model](A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print("Error: decomposition failed: %s" % exc, file=sys.stderr)
        return 1

    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
