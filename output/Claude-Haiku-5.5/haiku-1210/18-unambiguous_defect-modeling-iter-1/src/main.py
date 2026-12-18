"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV. If --model is omitted, every
algorithm is run. If --input is omitted, the default matrix file in the
default storage directory is used.
"""

import argparse
import sys

from config import DEFAULT_INPUT_FILE, resolve_input_path
from decomposition_service import DecompositionService
from utils.auxiliary import format_array
from utils.matrixFromFile import SUPPORTED_MODELS, load_array

USAGE = (
    "Usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm (LU, QR, HR, GR, URV); all are run if omitted\n"
    "  --input  path to a TXT matrix file (default: matrix.txt in the default storage path)"
)


class _ToolkitArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def parse_args(argv=None):
    parser = _ToolkitArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_MODELS),
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to the matrix data file",
    )
    return parser.parse_args(argv)


def _print_result(result, specs_names):
    print(f"=== {result.algorithmCode}: {specs_names} ===")
    print(f"Verified: {'yes' if result.isVerified else 'no'}")
    print(f"Rank: {result.computedRank}")
    for name, value in result.factors.items():
        print(f"{name}:")
        print(format_array(value))
    print()


def run(argv=None):
    args = parse_args(argv)
    service = DecompositionService()

    codes = [args.model] if args.model else service.algorithm_codes()
    raw_path = args.input_path if args.input_path else DEFAULT_INPUT_FILE
    input_path = resolve_input_path(raw_path)

    failures = 0
    for code in codes:
        try:
            matrix = load_array(input_path, code)
            result = service.decompose(code, matrix)
        except FileNotFoundError:
            print(f"Error: cannot open matrix file '{input_path}': file does not exist.",
                  file=sys.stderr)
            return 1
        except IsADirectoryError:
            print(f"Error: '{input_path}' is a directory, not a matrix file.", file=sys.stderr)
            return 1
        except PermissionError:
            print(f"Error: permission denied when reading '{input_path}'.", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"Error: cannot read matrix file '{input_path}': {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"Error [{code}]: {exc}", file=sys.stderr)
            failures += 1
            continue
        except Exception as exc:  # numerical or unexpected failure
            print(f"Error [{code}]: decomposition failed: {exc}", file=sys.stderr)
            failures += 1
            continue

        name = service.full_name(code)
        _print_result(result, name)

    return 1 if failures else 0


def main():
    sys.exit(run())


if __name__ == "__main__":
    main()
