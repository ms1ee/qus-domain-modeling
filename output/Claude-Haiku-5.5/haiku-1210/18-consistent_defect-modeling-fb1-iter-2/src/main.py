"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from service.decomposition_service import DecompositionService
from utils.matrixFromFile import load_array, get_default_storage_path
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        required=True,
        choices=list(DecompositionService.supported_models),
        type_=None,
    ) if False else None
    return parser


def _make_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        required=True,
        choices=list(DecompositionService.supported_models),
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="path to a whitespace-separated matrix file (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = _make_parser()
    args = parser.parse_args(argv)

    input_path = args.input_path or get_default_storage_path()

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: '{input_path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        factors = service.decompose(args.model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {args.model}")
    print("Input matrix A:")
    print_array(A)
    print(f"Rank: {rank_of_matrix(A)}")
    for label, matrix in factors.items():
        print(f"{label}:")
        print_array(matrix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
