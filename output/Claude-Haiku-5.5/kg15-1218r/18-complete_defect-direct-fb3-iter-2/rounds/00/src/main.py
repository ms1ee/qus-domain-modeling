"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --input is omitted, the default data file is used.
"""

import argparse
import os
import sys

# Make the src/ directory importable regardless of the current working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    load_array,
    default_data_path,
    MatrixFileError,
    SUPPORTED_MODELS,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("P (permutation)", P), ("L", L), ("U", U)]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


# Registry of algorithms: name -> runner returning labelled result matrices.
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=sorted(ALGORITHMS.keys()),
        required=True,
        metavar="ALGORITHM",
        help="Decomposition algorithm: LU, QR, HR, GR or URV (required).",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="Path to the matrix data file (default: data/matrix.txt).",
    )
    return parser


def _print_usage_and_exit(parser, message):
    parser.print_usage(sys.stderr)
    print(f"error: {message}", file=sys.stderr)
    print(
        "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        f"  ALGORITHM: {', '.join(sorted(ALGORITHMS.keys()))}",
        file=sys.stderr,
    )
    sys.exit(2)


def main(argv=None):
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        _print_usage_and_exit(parser, "missing required arguments: --model")

    args = parser.parse_args(argv)
    model = args.model
    if model not in ALGORITHMS:
        _print_usage_and_exit(parser, f"unsupported algorithm '{model}'")

    input_path = args.input if args.input is not None else default_data_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{input_path}' is not a valid text file", file=sys.stderr)
        return 1
    except (MatrixFileError, ValueError) as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    try:
        results = ALGORITHMS[model](A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, matrix in results:
        print(f"{label}:")
        print_array(matrix)

    return 0


if __name__ == "__main__":
    sys.exit(main())
