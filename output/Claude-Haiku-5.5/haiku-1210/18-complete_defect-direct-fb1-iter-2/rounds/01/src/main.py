import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)
  --input FILE_PATH   Matrix data file (default: data/<model>_matrix.txt)
  -h, --help          Show this help message and exit
"""

# Registry: model name -> (decomposition function, output labels)
# New algorithms can be added here without changing the command-line interface.
DECOMPOSERS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


class UsageError(Exception):
    """Raised when command-line parameters are invalid."""


def parse_args(argv):
    """Parse command-line arguments.

    Returns a tuple (model, input_path, show_help).
    """
    model = "LU"
    input_path = None
    show_help = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            show_help = True
            i += 1
            continue
        if arg.startswith("--model") or arg.startswith("--input"):
            if "=" in arg:
                name, value = arg.split("=", 1)
            else:
                name = arg
                if i + 1 >= len(argv):
                    raise UsageError(f"option {name} requires a value")
                value = argv[i + 1]
                i += 1
            if name == "--model":
                model = value.strip().upper()
                if model not in DECOMPOSERS:
                    raise UsageError(
                        f"invalid model '{value}'; choose one of: "
                        + ", ".join(SUPPORTED_MODELS)
                    )
            elif name == "--input":
                if not value:
                    raise UsageError("--input requires a non-empty file path")
                input_path = value
            else:
                raise UsageError(f"unknown option '{name}'")
            i += 1
            continue
        raise UsageError(f"unrecognized argument '{arg}'")
    return model, input_path, show_help


def run(model, input_path):
    """Load the matrix, print its rank, and print the decomposition factors."""
    func, labels = DECOMPOSERS[model]
    source = input_path if input_path is not None else default_path(model)

    A = load_array(input_path, model)

    print(f"Algorithm: {model}")
    print(f"Input file: {source}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    factors = func(A)
    for label, factor in zip(labels, factors):
        print(f"{label}:")
        print_array(factor)
    return 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path, show_help = parse_args(argv)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if show_help:
        print(USAGE)
        return 0

    try:
        return run(model, input_path)
    except FileNotFoundError as exc:
        print(f"Error: matrix data file not found: {exc.filename or exc}", file=sys.stderr)
        return 1
    except IsADirectoryError as exc:
        print(f"Error: expected a file but got a directory: {exc.filename or exc}", file=sys.stderr)
        return 1
    except PermissionError as exc:
        print(f"Error: permission denied reading file: {exc.filename or exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: unable to read matrix data file: {exc}", file=sys.stderr)
        return 1
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
