"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model   LU, QR, HR, GR or URV
    --input   path to a whitespace-separated matrix TXT file
              (defaults to data/matrix.txt in the project root)
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from decomposition_service import DecompositionService  # noqa: E402
from utils.auxiliary import print_array  # noqa: E402
from utils.data_config import get_default_data_path  # noqa: E402
from utils.matrixFromFile import load_array, VALID_MODELS  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        metavar="ALGORITHM",
        help="decomposition algorithm: " + ", ".join(VALID_MODELS),
    )
    parser.add_argument(
        "--input",
        metavar="FILE_PATH",
        help="matrix data file (space-separated values, '#' comments allowed)",
    )
    return parser


def print_usage_error(parser, message):
    parser.print_usage(sys.stderr)
    print(f"error: {message}", file=sys.stderr)
    print(
        f"Valid algorithms: {', '.join(VALID_MODELS)}. "
        "Run 'python main.py -h' for help.",
        file=sys.stderr,
    )


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print_usage_error(parser, "the --model option is required.")
        return 2
    model = args.model.upper()
    if model not in VALID_MODELS:
        print_usage_error(parser, f"invalid --model value '{args.model}'.")
        return 2

    input_path = args.input if args.input is not None else get_default_data_path()

    try:
        A = load_array(input_path, model)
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
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithm_code}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for name, matrix in result.factors:
        print(f"{name} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank: {result.rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
