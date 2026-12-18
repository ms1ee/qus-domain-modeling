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
from utils.matrixFromFile import load_array, get_default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


def _check_lu(A, f):
    return float(np.max(np.abs(f["P"] @ A - f["L"] @ f["U"])))


def _check_qr(A, f):
    return float(np.max(np.abs(A - f["Q"] @ f["R"])))


def _check_urv(A, f):
    return float(np.max(np.abs(A - f["U"] @ f["R"] @ f["V"].T)))


# Registry of algorithms: name -> (function, output names, reconstruction check).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P"), _check_lu),
    "QR": (gram_schmidt, ("Q", "R"), _check_qr),
    "HR": (householder_reflection, ("Q", "R"), _check_qr),
    "GR": (givens_rotation, ("Q", "R"), _check_qr),
    "URV": (URV_factorization, ("U", "R", "V"), _check_urv),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        metavar="FILE_PATH",
        default=None,
        help="path to matrix data file (default: %(default)s)"
        if False else "path to matrix data file (default: src/data/matrix.txt)",
    )
    return parser


def run(model, path):
    """Load the matrix, run the decomposition and print the results."""
    func, names, check = ALGORITHMS[model]
    A = load_array(path, model)

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A:")
    print_array(A)

    factors = func(A)
    if model == "LU":
        L, U, P = factors
        result = {"L": L, "U": U, "P": P}
    else:
        result = dict(zip(names, factors))

    for name in names:
        print(f"{name}:")
        print_array(result[name])

    print(f"Rank of A: {rank_of_matrix(A)}")
    print(f"Reconstruction error (max abs): {check(A, result):.3e}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print("error: --model is required (choose from LU, QR, HR, GR, URV)", file=sys.stderr)
        print("usage example: python main.py --model LU --input data.txt", file=sys.stderr)
        return 2

    path = args.input if args.input is not None else get_default_path()

    try:
        return run(args.model, path)
    except FileNotFoundError as exc:
        print(f"Error: {exc}. Check the path given with --input.", file=sys.stderr)
    except IsADirectoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
    except PermissionError:
        print(f"Error: permission denied when reading {path}", file=sys.stderr)
    except OSError as exc:
        print(f"Error: could not read {path}: {exc}", file=sys.stderr)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
