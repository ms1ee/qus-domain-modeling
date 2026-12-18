"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_data_path, VALID_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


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


# Registry of algorithms: model name -> runner returning named factors.
# New algorithms can be added here without changing the CLI interface.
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
        type=str.upper,
        choices=list(VALID_MODELS),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR (Gram-Schmidt), HR (Householder), "
             "GR (Givens), URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: data file for the model)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print(
            f"error: --model is required (choose from {', '.join(VALID_MODELS)})",
            file=sys.stderr,
        )
        return 2

    model = args.model
    path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: file not found: '{path}'", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{path}'", file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Error: cannot read '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {path}")
    print(f"Matrix A ({A.shape[0]} x {A.shape[1]}):")
    print_array(A)
    print()
    for name, M in results:
        print(f"{name} ({M.shape[0]} x {M.shape[1]}):")
        print_array(M)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
