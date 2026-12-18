"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  path to a whitespace-separated TXT matrix file\n"
)


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def build_parser():
    parser = _Parser(add_help=False, prog="main.py")
    parser.add_argument("--model", default=None)
    parser.add_argument("--input", dest="input_path", default=None)
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    service = DecompositionService()

    try:
        args = build_parser().parse_args(argv)
    except _UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    if args.model is None or args.input_path is None:
        print("Error: both --model and --input are required.", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1

    model = args.model.upper()
    if model not in service.availableModels:
        print(
            f"Error: invalid model '{args.model}'. Valid options: "
            f"{', '.join(service.availableModels)}",
            file=sys.stderr,
        )
        print(USAGE, file=sys.stderr)
        return 1

    try:
        matrix = load_array(args.input_path, model)
        result = service.decompose(model, matrix)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read file '{args.input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical or unexpected failures
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithmName}")
    print(f"Input shape: {matrix.shape[0]}x{matrix.shape[1]}")
    for label, factor in result.factors:
        print()
        print(f"{label} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    print()
    print(f"Rank: {result.rank}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
