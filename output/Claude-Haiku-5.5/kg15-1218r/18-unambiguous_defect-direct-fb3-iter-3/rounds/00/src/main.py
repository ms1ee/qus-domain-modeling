"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model   one of LU, QR, HR, GR, URV
    --input   path to a TXT matrix file (defaults to data/matrix.txt)
"""

import argparse
import sys

from model import LU, Gram_Schmidt, HouseHold, Givens, URV
from utils.auxiliary import print_array, rank_of_matrix
from utils.config import default_input_path
from utils.matrixFromFile import load_array

# Registry: model name -> (decomposition function, output labels).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU.LU_factorization, ["L", "U", "P"]),
    "QR": (Gram_Schmidt.gram_schmidt, ["Q", "R"]),
    "HR": (HouseHold.householder_reflection, ["Q", "R"]),
    "GR": (Givens.givens_rotation, ["Q", "R"]),
    "URV": (URV.URV_factorization, ["U", "R", "V"]),
}

USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _Parser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write(
            "Algorithms: " + ", ".join(ALGORITHMS.keys()) + "\n"
        )
        sys.exit(2)


def build_parser():
    parser = _Parser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (required)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.error("the --model argument is required")

    model = args.model.upper()
    if model not in ALGORITHMS:
        parser.error(
            f"invalid algorithm '{args.model}'; choose from {', '.join(ALGORITHMS.keys())}"
        )

    input_path = args.input if args.input is not None else default_input_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{input_path}' is not a valid UTF-8 text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]
    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {input_path}")
    print(f"Matrix shape: {A.shape[0]}x{A.shape[1]}")
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)

    print(f"Rank: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
