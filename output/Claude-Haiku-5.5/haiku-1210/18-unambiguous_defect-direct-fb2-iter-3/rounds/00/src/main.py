"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (decomposition function, output names in return order).
# Adding a new algorithm only requires adding an entry here (and to SUPPORTED_MODELS).
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm, one of: " + ", ".join(SUPPORTED_MODELS) + "\n"
    "  --input  path to a TXT matrix file (defaults to " + DEFAULT_DATA_PATH + ")\n"
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write("Error: " + str(message) + "\n")
        sys.stderr.write(USAGE_TEXT)
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default=None,
        help="decomposition algorithm: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to matrix data file (TXT)",
    )
    return parser


def run(model, input_path):
    """Load the matrix, run the decomposition, and print results.

    Returns a process exit code.
    """
    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print("Error: input file not found: '" + input_path + "'.", file=sys.stderr)
        print("Specify a valid file with --input FILE_PATH.", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: input path is a directory, not a file: '" + input_path + "'.", file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied reading '" + input_path + "'.", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print("Error: input file '" + input_path + "' is not a valid text file.", file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read input file '" + input_path + "': " + str(exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in '" + input_path + "': " + str(exc), file=sys.stderr)
        return 1

    func, names = ALGORITHMS[model]
    try:
        results = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print("Error: " + model + " decomposition failed: " + str(exc), file=sys.stderr)
        return 1

    m, n = A.shape
    print("Model: " + model)
    print("Input: " + input_path)
    print("Matrix size: " + str(m) + " x " + str(n))
    print()
    for name, mat in zip(names, results):
        print(name + ":")
        print_array(mat)
        print()
    print("Rank: " + str(rank_of_matrix(A)))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required (choose one of: "
                     + ", ".join(SUPPORTED_MODELS) + ")")

    input_path = args.input if args.input else DEFAULT_DATA_PATH
    return run(args.model, input_path)


if __name__ == "__main__":
    sys.exit(main())
