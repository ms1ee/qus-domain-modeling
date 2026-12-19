"""Matrix Decomposition Toolkit command-line entry point.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (default: LU)
    --input  path to matrix data file (default: <src>/data/<MODEL>.txt)
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_data_path, MODELS  # noqa: E402
from utils.auxiliary import print_array, print_array_full, rank_of_matrix  # noqa: E402


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input  matrix data file path (space- or comma-separated values,\n"
    "           '#' comments and blank lines allowed)"
)


class UsageError(Exception):
    pass


def _model_arg(value):
    name = value.upper()
    if name not in MODELS:
        raise argparse.ArgumentTypeError(
            f"invalid model '{value}'; choose from {', '.join(MODELS)}"
        )
    return name


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def build_parser():
    parser = _Parser(prog="main.py", add_help=True, usage=USAGE)
    parser.add_argument("--model", type=_model_arg, default="LU",
                        help="decomposition algorithm: LU, QR, HR, GR, URV")
    parser.add_argument("--input", dest="input_path", default=None,
                        help="matrix data file path")
    return parser


def _run_decomposition(model, A):
    """Run the selected algorithm and return a list of (label, matrix) pairs."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation)", P), ("L", L), ("U", U)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"unknown model '{model}'")


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except UsageError as e:
        print(f"error: {e}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    except SystemExit as e:  # --help
        return e.code if isinstance(e.code, int) else 0

    model = args.model
    input_path = args.input_path if args.input_path else default_data_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except IsADirectoryError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except PermissionError as e:
        print(f"error: permission denied reading '{input_path}': {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: could not read '{input_path}': {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"error: invalid matrix data: {e}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print()

    try:
        results = _run_decomposition(model, A)
    except ValueError as e:
        print(f"error: {model} decomposition failed: {e}", file=sys.stderr)
        return 1

    for label, M in results:
        print(f"{label} ({M.shape[0]}x{M.shape[1]}):")
        print_array(M)
        print()

    rank = rank_of_matrix(A)
    print(f"Rank of A: {rank}")
    print()
    print("Full-precision values:")
    print("Matrix A:")
    print_array_full(A)
    for label, M in results:
        print(f"{label}:")
        print_array_full(M)
    print(f"Rank: {rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
