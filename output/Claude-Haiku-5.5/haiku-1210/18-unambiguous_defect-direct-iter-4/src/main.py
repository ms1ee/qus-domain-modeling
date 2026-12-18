"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
If --input is omitted, the default data file is used.
"""

import argparse
import sys

import numpy as np

from model import ALGORITHMS
from utils.matrixFromFile import ALLOWED_MODELS, default_data_path, load_array
from utils.auxiliary import print_array, rank_of_matrix

USAGE = (
    "usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"
)


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"{USAGE}\nerror: {message}\n")
        sys.stderr.write("Run 'python main.py -h' for more information.\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        default="LU",
        type=str,
        help="decomposition algorithm: " + ", ".join(ALLOWED_MODELS) + " (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="path to the matrix data file (default: data/matrix.txt in the project root)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model.strip().upper()
    if model not in ALGORITHMS:
        parser.error(
            f"unsupported algorithm '{args.model}'; choose from "
            + ", ".join(ALLOWED_MODELS)
        )

    path = args.input if args.input is not None else default_data_path()
    if not str(path).strip():
        parser.error("--input must not be an empty path")

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        sys.stderr.write(f"error: matrix file not found: '{path}'\n")
        return 1
    except OSError as exc:
        reason = exc.strerror or str(exc)
        sys.stderr.write(f"error: cannot read matrix file '{path}': {reason}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"error: invalid matrix data in '{path}': {exc}\n")
        return 1

    func, labels = ALGORITHMS[model]
    try:
        results = func(A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        sys.stderr.write(f"error: {model} decomposition failed: {exc}\n")
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Matrix A (rank = {rank_of_matrix(A)}):")
    print_array(A)
    for label, matrix in zip(labels, results):
        print()
        print(f"{label}:")
        print_array(matrix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
