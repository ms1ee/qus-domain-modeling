"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_STORAGE_PATH, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm to run. One of: LU, QR, HR, GR, URV
                      (default: LU)
  --input FILE_PATH   Path to a matrix data file. Values are space-separated, rows are
                      newline-separated; lines starting with '#' and blank lines are ignored.
                      (default: {default})
  -h, --help          Show this usage message and exit.

Algorithms:
  LU   LU decomposition with partial pivoting (P @ A = L @ U)
  QR   QR decomposition based on Gram-Schmidt (A = Q @ R)
  HR   Orthogonal reduction based on Householder reflections (A = Q @ R)
  GR   Orthogonal reduction based on Givens rotations (A = Q @ R)
  URV  URV decomposition (A = U @ R @ V.T)
""".format(default=DEFAULT_STORAGE_PATH)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


def parse_arguments(argv):
    """Parse command-line arguments.

    Returns a tuple (model, input_path, show_help).
    Raises UsageError for invalid parameters.
    """
    model = "LU"
    input_path = DEFAULT_STORAGE_PATH
    show_help = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            show_help = True
            i += 1
        elif arg == "--model":
            if i + 1 >= len(argv):
                raise UsageError("missing value for --model")
            model = argv[i + 1].strip().upper()
            i += 2
        elif arg == "--input":
            if i + 1 >= len(argv):
                raise UsageError("missing value for --input")
            input_path = argv[i + 1]
            i += 2
        elif arg.startswith("--model="):
            model = arg.split("=", 1)[1].strip().upper()
            i += 1
        elif arg.startswith("--input="):
            input_path = arg.split("=", 1)[1]
            i += 1
        else:
            raise UsageError(f"unrecognized argument: {arg}")

    if not show_help and model not in SUPPORTED_MODELS:
        raise UsageError(
            f"invalid model '{model}'; expected one of: {', '.join(SUPPORTED_MODELS)}"
        )
    return model, input_path, show_help


def _print_section(title, A):
    print(f"{title} =")
    print_array(A)
    print()


def run_lu(A):
    L, U, P = LU_factorization(A)
    print("LU decomposition (P @ A = L @ U)")
    print()
    _print_section("P", P)
    _print_section("L", L)
    _print_section("U", U)


def run_qr(A):
    Q, R = gram_schmidt(A)
    print("QR decomposition based on Gram-Schmidt (A = Q @ R)")
    print()
    _print_section("Q", Q)
    _print_section("R", R)


def run_hr(A):
    Q, R = householder_reflection(A)
    print("Orthogonal reduction based on Householder reflections (A = Q @ R)")
    print()
    _print_section("Q", Q)
    _print_section("R", R)


def run_gr(A):
    Q, R = givens_rotation(A)
    print("Orthogonal reduction based on Givens rotations (A = Q @ R)")
    print()
    _print_section("Q", Q)
    _print_section("R", R)


def run_urv(A):
    U, R, V = URV_factorization(A)
    print("URV decomposition (A = U @ R @ V.T)")
    print()
    _print_section("U", U)
    _print_section("R", R)
    _print_section("V", V)


ALGORITHM_RUNNERS = {
    "LU": run_lu,
    "QR": run_qr,
    "HR": run_hr,
    "GR": run_gr,
    "URV": run_urv,
}


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path, show_help = parse_arguments(argv)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE_TEXT, file=sys.stderr)
        return 2

    if show_help:
        print(USAGE_TEXT)
        return 0

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {input_path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {input_path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid UTF-8 text file: {input_path}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {input_path}: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read input file {input_path}: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print()
    _print_section("A", A)

    runner = ALGORITHM_RUNNERS[model]
    runner(A)

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
