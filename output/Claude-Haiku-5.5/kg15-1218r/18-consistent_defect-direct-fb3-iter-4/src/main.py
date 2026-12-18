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
from utils.matrixFromFile import load_array, default_data_path, MODELS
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


# Registry of algorithms: model name -> runner returning labelled matrices.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        choices=MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (whitespace or comma separated); "
             "defaults to the data file stored for the chosen model",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(f"Usage: {USAGE}", file=sys.stderr)
        print("Error: --model is required. Choose one of: "
              + ", ".join(MODELS), file=sys.stderr)
        return 2

    model = args.model
    path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as exc:
        print(f"Error: input file not found: {path} ({exc})", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {path}",
              file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading input file: {path}",
              file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file {path}: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {path}: {exc}", file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input file: {path}")
    print(f"Input matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    for label, M in results:
        print()
        print(f"{label} ({M.shape[0]}x{M.shape[1]}):")
        print_array(M)

    return 0


if __name__ == "__main__":
    sys.exit(main())
