"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.data_store import DataStore
from utils.matrixFromFile import load_array

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV (required)\n"
    "  --input  FILE_PATH   matrix data file, space-separated values, '#' comments allowed\n"
    "                       (optional; defaults to the configured data path)"
)


class _UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def parse_arguments(argv, service):
    """Parse and validate arguments. Returns (model, input_path)."""
    parser = _ArgumentParser(prog="main.py", add_help=True, usage=USAGE)
    parser.add_argument("--model", default=None, help="decomposition algorithm")
    parser.add_argument("--input", dest="input_path", default=None, help="matrix file path")
    args = parser.parse_args(argv)

    if args.model is None:
        raise _UsageError("the --model argument is required")
    model = args.model.upper()
    if not service.is_supported(model):
        raise _UsageError(
            f"invalid model '{args.model}'; choose from {', '.join(service.supported_models())}"
        )
    return model, args.input_path


def run(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    service = DecompositionService()

    try:
        model, input_path = parse_arguments(argv, service)
    except _UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    store = DataStore()
    path = store.resolve_path(input_path)

    try:
        matrix = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: file not found: '{path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied reading '{path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid text file: '{path}'", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
        return 1

    try:
        result = service.decompose(model, matrix)
    except (ValueError, FloatingPointError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical linear algebra errors
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithm_name}")
    print(f"Input matrix shape: {matrix.shape[0]}x{matrix.shape[1]}")
    for name, factor in result.items():
        print(f"{name} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    print(f"Rank: {result.computed_rank}")
    return 0


if __name__ == "__main__":
    sys.exit(run())
