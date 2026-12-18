import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


# Registry: algorithm name -> (decomposition function, factor labels in return order).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

DEFAULT_MODEL = "LU"

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input FILE_PATH   matrix data file, space-separated values per line\n"
    f"                      (default: {DEFAULT_DATA_PATH})"
)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = _Parser(prog="main.py", add_help=True, usage=USAGE)
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=list(ALGORITHMS.keys()),
        default=DEFAULT_MODEL,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=DEFAULT_DATA_PATH,
        help="path to the matrix data file",
    )
    return parser


def run(model, input_path):
    func, labels = ALGORITHMS[model]

    try:
        matrix = load_array(input_path, model)
    except FileNotFoundError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
    except OSError as exc:
        sys.stderr.write(f"Error: cannot read input file '{input_path}': {exc.strerror or exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"Error: invalid matrix data in '{input_path}': {exc}\n")
        return 1

    try:
        factors = func(matrix)
    except (ValueError, np.linalg.LinAlgError) as exc:
        sys.stderr.write(f"Error: decomposition with {model} failed: {exc}\n")
        return 1

    print(f"Algorithm: {model}")
    print(f"Input matrix ({matrix.shape[0]}x{matrix.shape[1]}):")
    print_array(matrix)
    for label, factor in zip(labels, factors):
        print(f"{label}:")
        print_array(factor)
    print(f"Rank: {rank_of_matrix(matrix)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.model is None:
        sys.stderr.write(USAGE + "\n")
        return 1
    return run(args.model, args.input_path)


if __name__ == "__main__":
    sys.exit(main())
