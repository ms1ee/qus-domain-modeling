"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If omitted, all algorithms are run.
"""

import argparse
import os
import sys

import numpy as np

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, SUPPORTED_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

# Registry of decomposition algorithms: code -> (display name, function)
ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization),
    "QR": ("QR decomposition (Gram-Schmidt)", gram_schmidt),
    "HR": ("Orthogonal reduction (Householder)", householder_reflection),
    "GR": ("Orthogonal reduction (Givens)", givens_rotation),
    "URV": ("URV decomposition", URV_factorization),
}

# Labels for the factors returned by each algorithm, in return order
FACTOR_LABELS = {
    "LU": ("L", "U", "P"),
    "QR": ("Q", "R"),
    "HR": ("Q", "R"),
    "GR": ("Q", "R"),
    "URV": ("U", "R", "V"),
}

# DataStore default path
DEFAULT_INPUT_PATH = os.path.normpath(
    os.path.join(_THIS_DIR, "..", "data", "matrix.txt")
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: all)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help=f"matrix data file (default: {DEFAULT_INPUT_PATH})",
    )
    return parser


def print_usage_hint(parser):
    parser.print_usage(sys.stderr)
    print(
        "Run 'python main.py --help' for more information.",
        file=sys.stderr,
    )


def run_algorithm(code, A):
    """Run the decomposition for ``code`` on matrix ``A`` and print the factors."""
    name, func = ALGORITHMS[code]
    factors = func(A)
    labels = FACTOR_LABELS[code]
    print(f"=== {name} [{code}] ===")
    for label, matrix in zip(labels, factors):
        print(f"{label}:")
        print_array(matrix)
    print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path if args.input_path else DEFAULT_INPUT_PATH
    models = [args.model] if args.model else list(ALGORITHMS.keys())

    exit_code = 0
    for code in models:
        try:
            A = load_array(input_path, code)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            exit_code = 1
            continue

        if code == models[0]:
            print("Input matrix:")
            print_array(A)
            print(f"Rank: {rank_of_matrix(A)}")
            print()

        try:
            run_algorithm(code, A)
        except (np.linalg.LinAlgError, ValueError, RuntimeError) as exc:
            print(f"Error while running {code}: {exc}", file=sys.stderr)
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
</content>
