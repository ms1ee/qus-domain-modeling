"""Command-line entry point for the Matrix Decomposition Toolkit."""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


# Registry: model name -> (decomposition function, output labels).
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="Path to the matrix data file (default: data file for the chosen model)",
    )
    return parser


def usage_error(parser, message):
    parser.print_usage(sys.stderr)
    print(f"Error: {message}", file=sys.stderr)
    print(
        "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        f"  ALGORITHM must be one of: {', '.join(SUPPORTED_MODELS)}",
        file=sys.stderr,
    )
    return 2


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        return usage_error(parser, "the --model argument is required.")

    model = args.model.strip().upper()
    if model not in ALGORITHMS:
        return usage_error(
            parser,
            f"invalid algorithm '{args.model}'. Choose from: {', '.join(SUPPORTED_MODELS)}.",
        )

    path = args.input if args.input is not None else default_path(model)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: '{path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]

    try:
        results = func(A)
    except (ValueError, FloatingPointError, _LinAlgError) as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Input matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    print(f"Rank of A: {rank_of_matrix(A)}")

    for label, matrix in zip(labels, results):
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)

    return 0


try:
    from numpy.linalg import LinAlgError as _LinAlgError
except ImportError:  # pragma: no cover
    class _LinAlgError(Exception):
        pass


if __name__ == "__main__":
    sys.exit(main())
