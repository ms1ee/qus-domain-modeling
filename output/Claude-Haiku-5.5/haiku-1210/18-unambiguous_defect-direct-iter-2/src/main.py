"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)
    --input  Path to a TXT matrix file (default: the toolkit's default data file)
"""

import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry mapping model name -> (algorithm function, output labels).
# Adding a new algorithm only requires a new entry here (and in SUPPORTED_MODELS).
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"
DEFAULT_MODEL = "LU"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=DEFAULT_MODEL,
        help="decomposition algorithm (default: %(default)s)",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: %s)" % default_data_path(),
    )
    return parser


def _report_error(message):
    print("Error: " + message, file=sys.stderr)
    print("Usage: " + USAGE, file=sys.stderr)


def _describe_file_error(path, exc):
    if isinstance(exc, FileNotFoundError):
        return "input file not found: '%s'" % path
    if isinstance(exc, IsADirectoryError):
        return "input path is a directory, not a file: '%s'" % path
    if isinstance(exc, PermissionError):
        return "permission denied when reading '%s'" % path
    if isinstance(exc, UnicodeDecodeError):
        return "input file is not a valid text file: '%s'" % path
    return "cannot read input file '%s': %s" % (path, exc)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    path = args.input if args.input else default_data_path()

    try:
        A = load_array(path, model)
    except (OSError, UnicodeDecodeError) as exc:
        _report_error(_describe_file_error(path, exc))
        return 1
    except ValueError as exc:
        _report_error("invalid matrix data in '%s': %s" % (path, exc))
        return 1

    func, labels = ALGORITHMS[model]

    try:
        results = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        _report_error("%s decomposition failed: %s" % (model, exc))
        return 1

    print("Algorithm: %s" % model)
    print("Input file: %s" % path)
    print()
    for label, matrix in zip(labels, results):
        print("%s =" % label)
        print_array(matrix)
        print()

    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
