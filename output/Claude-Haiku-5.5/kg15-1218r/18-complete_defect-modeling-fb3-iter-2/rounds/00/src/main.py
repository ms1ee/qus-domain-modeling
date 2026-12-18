"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from service.decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import SUPPORTED_MODELS, load_array
from utils.storage_path import StoragePathManager

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"
DEFAULT_MODEL = "LU"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit.",
        epilog=(
            "ALGORITHM is one of: " + ", ".join(SUPPORTED_MODELS)
            + ". If --input is omitted the default data file is used."
        ),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV); default LU",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path (default: data/matrix.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse already printed usage and error message
        return exc.code if isinstance(exc.code, int) else 2

    model = args.model or DEFAULT_MODEL
    path = args.input or StoragePathManager().get_default_data_path()

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: data file not found: '{path}'", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: '{path}' is a directory, not a data file", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: '{path}' is not a valid text file", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{path}': {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input file: {path}")
    print(f"Input matrix shape: {A.shape[0]} x {A.shape[1]}")
    print(f"Input matrix rank: {rank_of_matrix(A)}")

    service = DecompositionService()
    try:
        result = service.run(model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical or unexpected failure
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for name, matrix in result.outputs.items():
        print(f"{name} ({matrix.shape[0]} x {matrix.shape[1]}):")
        print_array(matrix)
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
