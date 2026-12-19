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
from utils.matrixFromFile import load_array, DEFAULT_DATA_FILE, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


PROGRAM_USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit. Supported algorithms: "
                    + ", ".join(SUPPORTED_MODELS) + ".",
        usage=PROGRAM_USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default="LU",
        help="decomposition algorithm (LU, QR, HR, GR, URV); default: LU",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_DATA_FILE,
        help="path to the matrix data file (TXT); default: %(default)s",
    )
    return parser


def run_decomposition(model, A):
    """Run the selected decomposition and print the results."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        print("P (permutation matrix):")
        print_array(P)
        print("L:")
        print_array(L)
        print("U:")
        print_array(U)
        print("Check: max|P@A - L@U| = {:.3e}".format(
            float(np.max(np.abs(P @ A - L @ U)))))
    elif model in ("QR", "HR", "GR"):
        if model == "QR":
            Q, R = gram_schmidt(A)
        elif model == "HR":
            Q, R = householder_reflection(A)
        else:
            Q, R = givens_rotation(A)
        print("Q:")
        print_array(Q)
        print("R:")
        print_array(R)
        print("Check: max|A - Q@R| = {:.3e}".format(
            float(np.max(np.abs(A - Q @ R)))))
    elif model == "URV":
        U, R, V = URV_factorization(A)
        print("U:")
        print_array(U)
        print("R:")
        print_array(R)
        print("V:")
        print_array(V)
        print("Check: max|A - U@R@V.T| = {:.3e}".format(
            float(np.max(np.abs(A - U @ R @ V.T)))))
    else:  # pragma: no cover - guarded by argument validation
        raise ValueError("Unsupported model: " + str(model))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = str(args.model).strip().upper()
    if model not in SUPPORTED_MODELS:
        print("Error: invalid algorithm '{}'.".format(args.model), file=sys.stderr)
        print("Usage: " + PROGRAM_USAGE, file=sys.stderr)
        print("Valid algorithms: " + ", ".join(SUPPORTED_MODELS), file=sys.stderr)
        return 2

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as exc:
        print("Error: file not found: {}".format(args.input), file=sys.stderr)
        print("Detail: {}".format(exc), file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: '{}' is a directory, not a matrix file.".format(args.input),
              file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied when reading '{}'.".format(args.input),
              file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: could not read '{}': {}".format(args.input, exc), file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in '{}': {}".format(args.input, exc),
              file=sys.stderr)
        print("Usage: " + PROGRAM_USAGE, file=sys.stderr)
        return 1

    print("Algorithm: " + model)
    print("Input file: " + args.input)
    print("Input matrix A ({} x {}):".format(A.shape[0], A.shape[1]))
    print_array(A)
    print("Rank of A: {}".format(rank_of_matrix(A)))
    print()

    try:
        run_decomposition(model, A)
    except (np.linalg.LinAlgError, ValueError) as exc:
        print("Error: decomposition failed: {}".format(exc), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
