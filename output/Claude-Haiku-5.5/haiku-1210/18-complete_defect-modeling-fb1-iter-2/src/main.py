"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model   LU, QR, HR, GR or URV (required)
    --input   path to a matrix TXT file (optional; defaults to the
              default data file, data/matrix.txt)
"""

import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import (
    SUPPORTED_MODELS,
    DEFAULT_DATA_DIR,
    DEFAULT_INPUT_FILE,
    load_array,
    get_default_input_path,
)
from utils.auxiliary import print_array, rank_of_matrix


# Registry of decomposition algorithms: code -> (display name, function, factor labels).
# Adding a new algorithm only requires a new entry here (and in SUPPORTED_MODELS).
ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization, ("L", "U", "P")),
    "QR": ("QR decomposition based on Gram-Schmidt", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction based on Householder reduction", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction based on Givens reduction", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: " + ", ".join(SUPPORTED_MODELS) + " (required)\n"
    "  --input FILE_PATH   matrix data file (TXT). Default: " + DEFAULT_INPUT_FILE +
    " in the default data directory (" + DEFAULT_DATA_DIR + ")"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class HelpRequested(Exception):
    """Raised when the user asks for help."""


def parse_arguments(argv):
    """Parse command-line arguments.

    Returns:
        (model, input_path) where model is an upper-case algorithm code and
        input_path is a string or None (meaning the default data file).
    Raises:
        HelpRequested, UsageError
    """
    options = {"--model": None, "--input": None}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            raise HelpRequested()
        name, eq, value = arg.partition("=")
        if name not in options:
            raise UsageError(f"unknown argument '{arg}'")
        if not eq:
            i += 1
            if i >= len(argv):
                raise UsageError(f"option {name} requires a value")
            value = argv[i]
        if not value:
            raise UsageError(f"option {name} requires a non-empty value")
        if options[name] is not None:
            raise UsageError(f"option {name} specified more than once")
        options[name] = value
        i += 1

    model = options["--model"]
    if model is None:
        raise UsageError("--model is required")
    model = model.upper()
    if model not in SUPPORTED_MODELS:
        raise UsageError(
            f"unsupported algorithm '{options['--model']}'; "
            f"choose one of: {', '.join(SUPPORTED_MODELS)}"
        )
    return model, options["--input"]


def run(model, input_path):
    """Load the matrix, perform the decomposition and print the results."""
    name, func, labels = ALGORITHMS[model]
    A = load_array(input_path, model)
    factors = func(A)
    rank = rank_of_matrix(A)

    print(f"Algorithm: {model} - {name}")
    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank}")
    print()
    print("Matrix A:")
    print_array(A)
    for label, factor in zip(labels, factors):
        print()
        print(f"{label} ({factor.shape[0]} x {factor.shape[1]}):")
        print_array(factor)
    return 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path = parse_arguments(argv)
    except HelpRequested:
        print(USAGE)
        return 0
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if input_path is None:
        input_path = get_default_input_path()

    try:
        return run(model, input_path)
    except FileNotFoundError as exc:
        print(f"Error: file not found: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:
        print(f"Error: numerical failure during computation: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
