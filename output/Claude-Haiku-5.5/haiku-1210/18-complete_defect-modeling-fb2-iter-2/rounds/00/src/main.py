"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from decomposition_service import DecompositionService  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    DEFAULT_DATA_PATH,
    SUPPORTED_MODELS,
    load_array,
)

PROG = "main.py"
USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model   decomposition algorithm: {', '.join(SUPPORTED_MODELS)}\n"
    "  --input   path to matrix data file (TXT); default: "
    f"{os.path.normpath(DEFAULT_DATA_PATH)}"
)


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(USAGE + "\n")
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        prog=PROG,
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        help="path to matrix data file",
    )
    return parser


def run(model, input_path):
    service = DecompositionService()
    path = input_path if input_path is not None else DEFAULT_DATA_PATH
    matrix = load_array(path, model)

    factors = service.decompose(model, matrix)

    print(f"Algorithm: {model}")
    print(f"Input: {os.path.normpath(path)}")
    print("Input matrix:")
    print_array(matrix)
    for label, factor in factors:
        print(f"{label}:")
        print_array(factor)
    print(f"Rank: {rank_of_matrix(matrix)}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        print(USAGE)
        print("Error: --model is required (one of: " + ", ".join(SUPPORTED_MODELS) + ")")
        return 1

    try:
        return run(args.model, args.input_path)
    except FileNotFoundError:
        target = args.input_path if args.input_path is not None else DEFAULT_DATA_PATH
        print(f"Error: input file not found: {target}", file=sys.stderr)
        return 1
    except OSError as exc:
        target = args.input_path if args.input_path is not None else DEFAULT_DATA_PATH
        reason = exc.strerror or str(exc)
        print(f"Error: cannot read '{target}': {reason}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
