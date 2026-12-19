"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import sys

import numpy as np

from utils.matrixFromFile import FileError, SUPPORTED_MODELS, load_array
from utils.auxiliary import print_array
from service.decomposition_service import DecompositionService

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: "
    + ", ".join(SUPPORTED_MODELS) + "\n"
    "  --input FILE_PATH   TXT file containing the matrix (rows of numbers;\n"
    "                      lines starting with '#' and blank lines are ignored)\n"
    "Example: python main.py --model QR --input matrix.txt"
)


class UsageError(Exception):
    """Raised for invalid command-line parameters."""


def _take_value(argv, index, option):
    arg = argv[index]
    if "=" in arg:
        return arg.split("=", 1)[1], index + 1
    if index + 1 >= len(argv):
        raise UsageError(f"option {option} requires a value")
    return argv[index + 1], index + 2


def parse_args(argv):
    """Parse command-line arguments.

    Returns (model, input_path, show_help).
    """
    model = None
    input_path = None
    show_help = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            show_help = True
            i += 1
        elif arg == "--model" or arg.startswith("--model="):
            model, i = _take_value(argv, i, "--model")
        elif arg == "--input" or arg.startswith("--input="):
            input_path, i = _take_value(argv, i, "--input")
        else:
            raise UsageError(f"unrecognized argument '{arg}'")

    if show_help:
        return model, input_path, True

    if model is None:
        raise UsageError("--model is required")
    if model.upper() not in SUPPORTED_MODELS:
        raise UsageError(
            f"invalid model '{model}'; expected one of {', '.join(SUPPORTED_MODELS)}")
    if input_path is None or input_path == "":
        raise UsageError("--input is required")
    return model.upper(), input_path, False


def print_result(result, matrix):
    print(f"Algorithm: {result.algorithm_code}")
    for name, factor in zip(result.factor_names, result.factors):
        print(f"{name}:")
        print_array(factor)
    print(f"Rank: {result.rank}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path, show_help = parse_args(argv)
    except UsageError as exc:
        if argv and any(a in ("-h", "--help") for a in argv):
            print(USAGE)
            return 0
        print(f"error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if show_help:
        print(USAGE)
        return 0

    try:
        matrix = load_array(input_path, model)
    except FileError as exc:
        print(f"error: cannot load matrix file: {exc.message} "
              f"(file: {exc.file_path})", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    service = DecompositionService()
    try:
        result = service.decompose(model, matrix)
    except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
        print(f"error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print_result(result, matrix)
    return 0


if __name__ == "__main__":
    sys.exit(main())
