"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file for the chosen model is used.
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_path, SUPPORTED_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm, one of: "
    + ", ".join(SUPPORTED_MODELS) + "\n"
    "  --input  path to a matrix data file (space- or comma-separated values;\n"
    "           lines starting with '#' and blank lines are ignored)\n"
    "If --input is omitted, the default data file for the model is used."
)


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def _build_parser():
    parser = _UsageParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path",
    )
    return parser


def _print_section(title, matrix):
    print(f"{title}:")
    print_array(matrix)
    print()


def _run_algorithm(model, A):
    """Run the chosen decomposition and return a list of (label, matrix) pairs
    together with a verification residual."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        outputs = [("P", P), ("L", L), ("U", U)]
        residual = np.linalg.norm(P @ A - L @ U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        outputs = [("Q", Q), ("R", R)]
        residual = np.linalg.norm(A - Q @ R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        outputs = [("Q", Q), ("R", R)]
        residual = np.linalg.norm(A - Q @ R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        outputs = [("Q", Q), ("R", R)]
        residual = np.linalg.norm(A - Q @ R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        outputs = [("U", U), ("R", R), ("V", V)]
        residual = np.linalg.norm(A - U @ R @ V.T)
    else:  # pragma: no cover - guarded by argparse choices
        raise ValueError(f"unsupported model: {model}")
    return outputs, float(residual)


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")

    model = args.model
    try:
        path = args.input if args.input is not None else default_path(model)
        A = load_array(path, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(f"Error: could not read matrix data: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print()
    _print_section("Input matrix A", A)

    try:
        outputs, residual = _run_algorithm(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, matrix in outputs:
        _print_section(f"Matrix {label}", matrix)

    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    print(f"Reconstruction residual (Frobenius norm): {residual!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
