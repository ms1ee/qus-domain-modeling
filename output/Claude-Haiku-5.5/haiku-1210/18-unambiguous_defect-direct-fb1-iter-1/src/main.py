"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If --input is omitted, the default data file is used.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path
from utils.auxiliary import print_array, rank_of_matrix


# Registry: algorithm name -> (decomposition function, labels of returned factors).
# To add a new algorithm, add one entry here; existing entries are unaffected.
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
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="path to matrix data file (default: %s)" % default_data_path(),
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    path = args.input_path if args.input_path else default_data_path()
    model = args.model

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print("Error: matrix file not found: %s" % path, file=sys.stderr)
        print("Usage: %s" % USAGE, file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: path is a directory, not a file: %s" % path, file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied reading file: %s" % path, file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print("Error: file is not a valid text file: %s" % path, file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read file %s: %s" % (path, exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in %s: %s" % (path, exc), file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]
    try:
        results = func(A)
    except ValueError as exc:
        print("Error: cannot apply %s decomposition: %s" % (model, exc), file=sys.stderr)
        return 1

    print("Algorithm: %s" % model)
    print("Input file: %s" % path)
    print("Input matrix A (%d x %d):" % A.shape)
    print_array(A)
    print()

    for label, factor in zip(labels, results):
        print("%s (%d x %d):" % (label, factor.shape[0], factor.shape[1]))
        print_array(factor)
        print()

    print("Rank of A: %d" % rank_of_matrix(A))
    return 0


if __name__ == "__main__":
    sys.exit(main())
