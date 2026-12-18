"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

# Make the src/ directory importable when this file is run directly.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import numpy as np  # noqa: E402

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


# Registry of supported algorithms.
# Each entry: (callable, names of the returned factors in order).
# Adding a new algorithm only requires adding an entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Decomposition algorithm: LU, QR, HR, GR or URV.",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="Path to the matrix data file (space- or comma-separated values).",
    )
    return parser


def print_usage(parser: argparse.ArgumentParser) -> None:
    parser.print_usage(sys.stderr)
    print(
        "Options:\n"
        "  --model ALGORITHM   one of: " + ", ".join(ALGORITHMS.keys()) + "\n"
        "  --input FILE_PATH   matrix data file\n"
        "Example:\n"
        "  python main.py --model LU --input matrix.txt",
        file=sys.stderr,
    )


def run(model: str, input_path: str) -> int:
    func, factor_names = ALGORITHMS[model]

    A = load_array(input_path, model)
    results = func(A)
    if not isinstance(results, tuple):
        results = (results,)

    print(f"Algorithm: {model}")
    print(f"Input shape: {A.shape[0]} x {A.shape[1]}")
    for name, matrix in zip(factor_names, results):
        print(f"{name}:")
        print_array(matrix)

    rank = rank_of_matrix(A)
    print(f"Rank: {rank}")
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None or args.input_path is None:
        print_usage(parser)
        return 1

    model = args.model.upper()
    if model not in ALGORITHMS:
        print(
            f"Error: invalid algorithm '{args.model}'. "
            f"Choose from: {', '.join(ALGORITHMS.keys())}.",
            file=sys.stderr,
        )
        print_usage(parser)
        return 1

    try:
        return run(model, args.input_path)
    except FileNotFoundError:
        print(f"Error: input file not found: '{args.input_path}'.", file=sys.stderr)
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{args.input_path}'.", file=sys.stderr)
    except PermissionError:
        print(f"Error: permission denied reading '{args.input_path}'.", file=sys.stderr)
    except UnicodeDecodeError:
        print(f"Error: input file '{args.input_path}' is not a valid text file.", file=sys.stderr)
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{args.input_path}': {exc}", file=sys.stderr)
    except np.linalg.LinAlgError as exc:
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
    except OSError as exc:
        print(f"Error: could not read '{args.input_path}': {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
