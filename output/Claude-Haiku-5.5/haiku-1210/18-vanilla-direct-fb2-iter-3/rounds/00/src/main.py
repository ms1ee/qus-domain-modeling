"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
FILE_PATH defaults to the project's default data file (data/matrix.txt).
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, MatrixFileError
from utils.auxiliary import print_array, rank_of_matrix


VALID_MODELS = ("LU", "QR", "HR", "GR", "URV")

USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM  decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input  FILE_PATH  matrix data file (space-separated TXT; '#' comment lines allowed)"
)


class _UsageArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write(USAGE_TEXT + "\n")
        sys.exit(2)


def build_parser():
    parser = _UsageArgumentParser(
        prog="python main.py",
        description="Matrix Decomposition Toolkit",
        epilog=USAGE_TEXT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.strip().upper(),
        default="LU",
        choices=VALID_MODELS,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR, URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path (default: data/matrix.txt)",
    )
    return parser


def _print_labeled(label, A):
    print(f"{label}:")
    print_array(A)
    print()


def _run_algorithm(model, A):
    """Run the selected decomposition and print its results."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        _print_labeled("L", L)
        _print_labeled("U", U)
        _print_labeled("P", P)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        _print_labeled("Q", Q)
        _print_labeled("R", R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        _print_labeled("Q", Q)
        _print_labeled("R", R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        _print_labeled("Q", Q)
        _print_labeled("R", R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        _print_labeled("U", U)
        _print_labeled("R", R)
        _print_labeled("V", V)
    else:  # pragma: no cover - guarded by argparse choices
        raise ValueError(f"unknown model: {model}")


def run(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path if args.input_path else default_data_path()
    model = args.model

    try:
        A = load_array(input_path, model)
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix for model {model}: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {input_path}")
    print(f"Shape: {A.shape[0]} x {A.shape[1]}")
    print()
    print("Input matrix A:")
    print_array(A)
    print()

    try:
        _run_algorithm(model, A)
    except (ValueError, FloatingPointError, RuntimeError) as exc:
        print(f"Error: decomposition failed with {model}: {exc}", file=sys.stderr)
        return 1

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main():
    sys.exit(run())


if __name__ == "__main__":
    main()
