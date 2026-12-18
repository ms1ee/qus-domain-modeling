"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (algorithm function, names of its return values in order).
# Adding a new algorithm only requires adding an entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix TXT file (default: %s)" % default_data_path(),
    )
    return parser


def print_usage_error(parser, message):
    parser.print_usage(sys.stderr)
    sys.stderr.write("error: %s\n" % message)
    sys.stderr.write("Run with a valid --model (%s) and an optional --input FILE_PATH.\n"
                     % ", ".join(ALGORITHMS.keys()))


def run(model, input_path):
    """Load the matrix, run the chosen decomposition and print results."""
    path = input_path if input_path is not None else default_data_path()

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        sys.stderr.write("error: input file not found: %s\n" % path)
        return 1
    except IsADirectoryError:
        sys.stderr.write("error: input path is a directory, not a file: %s\n" % path)
        return 1
    except PermissionError:
        sys.stderr.write("error: permission denied when reading: %s\n" % path)
        return 1
    except UnicodeDecodeError:
        sys.stderr.write("error: input file is not a valid UTF-8 text file: %s\n" % path)
        return 1
    except OSError as exc:
        sys.stderr.write("error: cannot read input file %s: %s\n" % (path, exc))
        return 1
    except ValueError as exc:
        sys.stderr.write("error: invalid matrix data: %s\n" % exc)
        return 1

    func, names = ALGORITHMS[model]

    try:
        results = func(A)
    except ValueError as exc:
        sys.stderr.write("error: %s decomposition failed: %s\n" % (model, exc))
        return 1

    print("Model: %s" % model)
    print("Input: %s" % path)
    print("Matrix A (%d x %d):" % A.shape)
    print_array(A)
    print()

    for name, matrix in zip(names, results):
        print("%s (%d x %d):" % (name, matrix.shape[0], matrix.shape[1]))
        print_array(matrix)
        print()

    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print_usage_error(parser, "the --model argument is required")
        return 2

    if args.model not in SUPPORTED_MODELS:
        print_usage_error(parser, "unsupported model '%s'" % args.model)
        return 2

    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
