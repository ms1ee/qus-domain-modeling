import argparse
import sys

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, SUPPORTED_MODELS, default_data_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default="LU",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (whitespace or comma separated); "
             "defaults to the stored data file for the chosen model",
    )
    return parser


def _run_decomposition(model, A):
    """Return (labelled_results, residual_norm)."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        residual = np.linalg.norm(P @ A - L @ U)
        return [("L", L), ("U", U), ("P", P)], residual
    if model == "QR":
        Q, R = gram_schmidt(A)
        residual = np.linalg.norm(Q @ R - A)
        return [("Q", Q), ("R", R)], residual
    if model == "HR":
        Q, R = householder_reflection(A)
        residual = np.linalg.norm(Q @ R - A)
        return [("Q", Q), ("R", R)], residual
    if model == "GR":
        Q, R = givens_rotation(A)
        residual = np.linalg.norm(Q @ R - A)
        return [("Q", Q), ("R", R)], residual
    if model == "URV":
        U, R, V = URV_factorization(A)
        residual = np.linalg.norm(U @ R @ V.T - A)
        return [("U", U), ("R", R), ("V", V)], residual
    raise ValueError(f"unsupported model: {model}")


def main(argv=None):
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        # argparse has already printed usage/error details for invalid parameters
        print(USAGE, file=sys.stderr)
        return 2

    model = args.model
    input_path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: '{input_path}' is a directory, not a matrix data file.", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{input_path}'.", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: '{input_path}' is not a valid text file.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Input matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print()

    try:
        results, residual = _run_decomposition(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for name, mat in results:
        print(f"{name} ({mat.shape[0]}x{mat.shape[1]}):")
        print_array(mat)
        print()

    print(f"Reconstruction error (2-norm): {float(residual)!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
