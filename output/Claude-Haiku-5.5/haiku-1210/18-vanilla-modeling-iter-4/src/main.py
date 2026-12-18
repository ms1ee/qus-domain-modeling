"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model   LU, QR, HR, GR or URV (required)
    --input   path to a whitespace-separated matrix TXT file
              (defaults to <project>/data/matrix.txt)
"""

import sys

from service import DecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import MatrixFileError, default_data_path, load_array, SUPPORTED_MODELS

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model  ALGORITHM   decomposition algorithm: {', '.join(SUPPORTED_MODELS)} (required)\n"
    "  --input  FILE_PATH   matrix data file (space-separated values; '#' comment lines allowed)\n"
    "                       default: data/matrix.txt in the project directory"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


def parse_arguments(argv):
    """Parse command-line arguments. Returns (model, input_path)."""
    model = None
    input_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            raise UsageError("")
        if arg.startswith("--model") or arg.startswith("--input"):
            if "=" in arg:
                name, value = arg.split("=", 1)
            else:
                name = arg
                i += 1
                if i >= len(argv):
                    raise UsageError(f"Missing value for {name}.")
                value = argv[i]
            if name == "--model":
                model = value
            elif name == "--input":
                input_path = value
            else:
                raise UsageError(f"Unknown argument: {name}")
        else:
            raise UsageError(f"Unknown argument: {arg}")
        i += 1

    if model is None:
        raise UsageError("The --model argument is required.")
    if model.upper() not in SUPPORTED_MODELS:
        raise UsageError(
            f"Invalid model '{model}'. Supported values: {', '.join(SUPPORTED_MODELS)}."
        )
    if input_path is None:
        input_path = default_data_path()
    if not input_path.strip():
        raise UsageError("The --input argument must not be empty.")
    return model.upper(), input_path


def print_result(result):
    print(f"Algorithm: {result.algorithmCode}")
    if not result.isSuccessful:
        print(f"Decomposition failed: {result.errorMessage}")
        return
    for name, matrix in result.factors.items():
        print(f"{name} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank: {result.computedRank}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    try:
        model, input_path = parse_arguments(argv)
    except UsageError as exc:
        if str(exc):
            print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    try:
        A = load_array(input_path, model)
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    service = DecompositionService()
    try:
        result = service.run(model, A)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    print_result(result)
    return 0 if result.isSuccessful else 1


if __name__ == "__main__":
    sys.exit(main())
