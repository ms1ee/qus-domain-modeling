"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV
    --input  path to a matrix TXT file (defaults to the model's data file)
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation, P @ A = L @ U)", P),
            ("L", L),
            ("U", U)]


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


# Registry of algorithms. New algorithms can be added here without changing
# the existing command-line interface.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit "
                    "(LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]")
    parser.add_argument(
        "--model", type=lambda s: s.upper(), default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: %s" % ", ".join(VALID_MODELS))
    parser.add_argument(
        "--input", default=None, metavar="FILE_PATH",
        help="matrix data file (TXT); defaults to the model's data file")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print("error: --model is required (choose from %s)"
              % ", ".join(VALID_MODELS), file=sys.stderr)
        return 2
    if args.model not in ALGORITHMS:
        parser.print_usage(sys.stderr)
        print("error: invalid model %r (choose from %s)"
              % (args.model, ", ".join(VALID_MODELS)), file=sys.stderr)
        return 2

    try:
        A = load_array(args.input, args.model)
    except FileNotFoundError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    except IsADirectoryError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    except PermissionError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    except OSError as e:
        print("error: could not read input file: %s" % e, file=sys.stderr)
        return 1
    except ValueError as e:
        print("error: invalid matrix data: %s" % e, file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[args.model](A)
    except ValueError as e:
        print("error: decomposition failed: %s" % e, file=sys.stderr)
        return 1

    print("Algorithm: %s" % args.model)
    print("Input matrix A (%dx%d):" % A.shape)
    print_array(A)
    for label, M in results:
        print()
        print("%s (%dx%d):" % (label, M.shape[0], M.shape[1]))
        print_array(M)
    print()
    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
