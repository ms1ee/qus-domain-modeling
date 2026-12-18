"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  path to a matrix data file (TXT)\n"
    "  Both options are required."
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


def parse_arguments(argv):
    """Parse command-line arguments.

    Returns:
        (model, input_path) tuple.
    """
    model = None
    input_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            raise SystemExit(USAGE_EXIT_HELP)
        name, value = None, None
        if arg.startswith("--model") or arg.startswith("--input"):
            if "=" in arg:
                name, value = arg.split("=", 1)
            else:
                name = arg
                if i + 1 >= len(argv):
                    raise UsageError(f"Option '{name}' requires a value.")
                i += 1
                value = argv[i]
        else:
            raise UsageError(f"Unrecognized argument: '{arg}'.")

        if name == "--model":
            model = value.upper()
        elif name == "--input":
            input_path = value
        else:
            raise UsageError(f"Unrecognized option: '{name}'.")
        i += 1

    if model is None:
        raise UsageError("Missing required option: --model.")
    if model not in SUPPORTED_MODELS:
        raise UsageError(
            f"Invalid algorithm '{model}'. Choose one of: {', '.join(SUPPORTED_MODELS)}."
        )
    if not input_path:
        raise UsageError("Missing required option: --input.")
    return model, input_path


USAGE_EXIT_HELP = 0


def run_decomposition(model, A):
    """Run the selected decomposition.

    Returns:
        list of (label, matrix) pairs to print.
    """
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("P (permutation):", P), ("L (lower):", L), ("U (upper):", U)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q (orthonormal columns):", Q), ("R (upper):", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q (orthogonal):", Q), ("R (upper):", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q (orthogonal):", Q), ("R (upper):", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U (orthogonal):", U), ("R (lower):", R), ("V (orthogonal):", V)]
    raise UsageError(f"Invalid algorithm '{model}'.")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path = parse_arguments(argv)
    except SystemExit:
        print(USAGE)
        return 0
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except IsADirectoryError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"File error: permission denied when reading '{input_path}'.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"File error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    try:
        results = run_decomposition(model, A)
    except ValueError as exc:
        print(f"Decomposition error: {exc}", file=sys.stderr)
        return 1

    for label, matrix in results:
        print(label)
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
