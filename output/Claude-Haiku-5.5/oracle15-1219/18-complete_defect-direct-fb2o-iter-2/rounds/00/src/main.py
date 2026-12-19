"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV (default: LU)
    --input  path to the matrix TXT file (default: data/matrix.txt)
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.config import SUPPORTED_MODELS, resolve_input_path
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix

# Registry: model name -> (algorithm function, output labels).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"

EPILOG = """examples:
  python main.py --model LU --input matrix.txt
  python main.py --model URV --input data/matrix.txt
  python main.py --input matrix.txt        (defaults to --model LU)
"""


class _UsageParser(argparse.ArgumentParser):
    """ArgumentParser that prints full usage instructions on invalid input."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n"
                     f"Run 'python main.py --help' for usage instructions.\n")


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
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
        help="path to the matrix data file (default: data/matrix.txt)",
    )
    return parser


def run(model, path):
    """Load the matrix, run the decomposition, and print the results."""
    try:
        A = load_array(path, model)
    except OSError as exc:
        reason = exc.strerror or str(exc)
        print(f"Error: cannot read matrix file '{path}': {reason}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    algorithm, labels = ALGORITHMS[model]
    try:
        results = algorithm(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {path}")
    print("Matrix A:")
    print_array(A)
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    path = resolve_input_path(args.input)
    return run(args.model, path)


if __name__ == "__main__":
    sys.exit(main())
