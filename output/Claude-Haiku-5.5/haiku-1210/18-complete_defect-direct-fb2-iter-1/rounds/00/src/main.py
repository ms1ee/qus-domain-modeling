"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (default: LU)
    --input  path to a matrix TXT file (default: data/<ALGORITHM>.txt)
"""

import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, default_path, VALID_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input FILE_PATH   matrix data file (default: data/<ALGORITHM>.txt)"
)


class UsageError(ValueError):
    """Raised when command-line arguments are invalid."""


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation)", P), ("L", L), ("U", U)]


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


# Registry of algorithms: model name -> runner returning labelled factors.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def parse_args(argv):
    """Parse command-line arguments.

    Returns (model, input_path) or None if help was requested.
    Raises UsageError for invalid arguments.
    """
    model = "LU"
    input_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            return None
        if arg == "--model" or arg.startswith("--model="):
            if arg == "--model":
                if i + 1 >= len(argv):
                    raise UsageError("option --model requires a value")
                value = argv[i + 1]
                i += 2
            else:
                value = arg.split("=", 1)[1]
                i += 1
            value = value.strip().upper()
            if value not in VALID_MODELS:
                raise UsageError(
                    f"invalid model '{value}'; valid options are: {', '.join(VALID_MODELS)}"
                )
            model = value
            continue
        if arg == "--input" or arg.startswith("--input="):
            if arg == "--input":
                if i + 1 >= len(argv):
                    raise UsageError("option --input requires a file path")
                value = argv[i + 1]
                i += 2
            else:
                value = arg.split("=", 1)[1]
                i += 1
            if not value:
                raise UsageError("option --input requires a non-empty file path")
            input_path = value
            continue
        raise UsageError(f"unrecognized argument '{arg}'")
    return model, input_path


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        parsed = parse_args(argv)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if parsed is None:
        print(USAGE)
        return 0

    model, input_path = parsed
    display_path = input_path if input_path is not None else default_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except PermissionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except IsADirectoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{display_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        factors = ALGORITHMS[model](A)
    except (ValueError, FloatingPointError, OverflowError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical linear algebra failures
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {display_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print()
    print("Matrix A:")
    print_array(A)
    print()
    for label, M in factors:
        print(f"{label}:")
        print_array(M)
        print()
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
