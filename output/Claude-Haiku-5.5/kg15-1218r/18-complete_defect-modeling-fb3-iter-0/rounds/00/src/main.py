"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (default: LU)
    --input  matrix data file (default: <project>/data/matrix.txt)
"""

import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

DEFAULT_MODEL = "LU"

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model  decomposition algorithm, one of: {', '.join(SUPPORTED_MODELS)} "
    f"(default: {DEFAULT_MODEL})\n"
    "  --input  path to a matrix data TXT file "
    "(default: data/matrix.txt in the project directory)\n"
    "  -h, --help  show this message and exit"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


def parse_arguments(argv):
    """Parse argv (without program name) into (model, input_path)."""
    model = None
    input_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            raise UsageError(None)
        if arg.startswith("--model=") or arg.startswith("--input="):
            key, value = arg.split("=", 1)
            if not value:
                raise UsageError(f"missing value for {key}")
        elif arg in ("--model", "--input"):
            if i + 1 >= len(argv):
                raise UsageError(f"missing value for {arg}")
            key, value = arg, argv[i + 1]
            i += 1
        else:
            raise UsageError(f"unrecognized argument '{arg}'")

        if key == "--model":
            if model is not None:
                raise UsageError("--model given more than once")
            if value.upper() not in SUPPORTED_MODELS:
                raise UsageError(
                    f"invalid model '{value}'; expected one of {', '.join(SUPPORTED_MODELS)}"
                )
            model = value.upper()
        else:
            if input_path is not None:
                raise UsageError("--input given more than once")
            input_path = value
        i += 1

    if model is None:
        model = DEFAULT_MODEL
    if input_path is None:
        input_path = default_input_path()
    return model, input_path


def run_decomposition(model, A):
    """Run the selected algorithm and print its factors and the matrix rank."""
    print(f"Model: {model}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    if model == "LU":
        L, U, P = LU_factorization(A)
        print("P (permutation):")
        print_array(P)
        print("L:")
        print_array(L)
        print("U:")
        print_array(U)
        err = np.linalg.norm(P @ A - L @ U)
    elif model == "QR":
        Q, R = gram_schmidt(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
        err = np.linalg.norm(A - Q @ R)
    elif model == "HR":
        Q, R = householder_reflection(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
        err = np.linalg.norm(A - Q @ R)
    elif model == "GR":
        Q, R = givens_rotation(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
        err = np.linalg.norm(A - Q @ R)
    elif model == "URV":
        U, R, V = URV_factorization(A)
        print("U:")
        print_array(U)
        print("R:")
        print_array(R)
        print("V:")
        print_array(V)
        err = np.linalg.norm(A - U @ R @ V.T)
    else:
        raise ValueError(f"unsupported model '{model}'")

    print(f"Reconstruction error: {err:.3e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path = parse_arguments(argv)
    except UsageError as exc:
        if exc.args and exc.args[0] is not None:
            print(f"Error: {exc.args[0]}", file=sys.stderr)
            print(USAGE, file=sys.stderr)
            return 2
        print(USAGE)
        return 0

    try:
        A = load_array(input_path, model)
    except OSError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Data error: {exc}", file=sys.stderr)
        return 1

    try:
        run_decomposition(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Computation error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
