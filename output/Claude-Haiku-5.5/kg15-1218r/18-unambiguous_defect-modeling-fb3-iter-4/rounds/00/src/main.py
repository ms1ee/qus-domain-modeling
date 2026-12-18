"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys
import time
from collections import namedtuple

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, DEFAULT_DATA_DIRECTORY  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   matrix data file (values separated by commas,\n"
    "                      semicolons, tabs or spaces; '#' starts a comment)\n"
    f"  Relative file names are also searched in: {DEFAULT_DATA_DIRECTORY}"
)


def _verify_lu(A, L, U, P):
    return float(np.linalg.norm(P @ A - L @ U))


def _verify_qr(A, Q, R):
    return float(np.linalg.norm(Q @ R - A))


def _verify_urv(A, U, R, V):
    return float(np.linalg.norm(U @ R @ V.T - A))


# Registry of algorithms. Adding a new algorithm only requires a new entry.
# Each entry: description, function returning factors, labels for the factors,
# and a verification function returning the reconstruction error norm.
AlgorithmSpec = namedtuple("AlgorithmSpec", "description function labels verify")

ALGORITHMS = {
    "LU": AlgorithmSpec(
        "LU decomposition (partial pivoting)",
        LU_factorization,
        ("P", "L", "U"),
        _verify_lu,
    ),
    "QR": AlgorithmSpec(
        "QR decomposition (Gram-Schmidt)",
        gram_schmidt,
        ("Q", "R"),
        _verify_qr,
    ),
    "HR": AlgorithmSpec(
        "Orthogonal reduction (Householder)",
        householder_reflection,
        ("Q", "R"),
        _verify_qr,
    ),
    "GR": AlgorithmSpec(
        "Orthogonal reduction (Givens)",
        givens_rotation,
        ("Q", "R"),
        _verify_qr,
    ),
    "URV": AlgorithmSpec(
        "URV decomposition",
        URV_factorization,
        ("U", "R", "V"),
        _verify_urv,
    ),
}


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid input."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"Error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageArgumentParser(
        prog="main.py",
        add_help=True,
        description="Matrix decomposition toolkit.",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(ALGORITHMS.keys()),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path",
    )
    return parser


def run_algorithm(name, A):
    """Run the named algorithm on A.

    Returns (labeled_factors, elapsed_ms, error_norm).
    """
    spec = ALGORITHMS[name]
    start = time.perf_counter()
    factors = spec.function(A)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    error = spec.verify(A, *factors)
    labeled = list(zip(spec.labels, factors))
    return labeled, elapsed_ms, error


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None and args.input_path is None:
        print(USAGE)
        return 1
    if args.model is None:
        parser.error("the --model argument is required")
    if args.input_path is None:
        parser.error("the --input argument is required")

    try:
        A = load_array(args.input_path, args.model)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        labeled, elapsed_ms, error = run_algorithm(args.model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    spec = ALGORITHMS[args.model]
    rows, cols = A.shape
    scale = max(1.0, float(np.linalg.norm(A)))
    is_valid = error <= 1e-8 * scale

    print(f"Algorithm: {args.model} - {spec.description}")
    print(f"Input matrix ({rows}x{cols}):")
    print_array(A)
    print()
    for label, matrix in labeled:
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
        print()
    print(f"Rank: {rank_of_matrix(A)}")
    print(f"Computation time: {elapsed_ms:.3f} ms")
    print(f"Reconstruction error: {error:.3e}")
    print(f"Valid: {'yes' if is_valid else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
