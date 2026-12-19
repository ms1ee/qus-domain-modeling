"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py --model ALGORITHM --input FILE_PATH

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import sys

import numpy as np

from service.decomposition_service import DecompositionService
from utils.auxiliary import print_array, print_array_full, rank_of_matrix
from utils.data_paths import DefaultPathManager
from utils.matrixFromFile import SUPPORTED_MODELS, load_array

USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: " + ", ".join(SUPPORTED_MODELS) + "\n"
    "  --input  path to a matrix data file (whitespace- or comma-separated;\n"
    "           lines starting with '#' and blank lines are ignored)"
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        epilog=USAGE_TEXT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--model",
        default=None,
        help="decomposition algorithm: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--input",
        default=None,
        help="path to the matrix data file",
    )
    return parser


def _print_error(message):
    sys.stderr.write(f"Error: {message}\n")


def run(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        _print_error(
            "the --model option is required (choose from "
            + ", ".join(SUPPORTED_MODELS) + ")"
        )
        return 2
    model = args.model.upper()
    if model not in SUPPORTED_MODELS:
        parser.print_usage(sys.stderr)
        _print_error(
            f"invalid --model value '{args.model}' (choose from "
            + ", ".join(SUPPORTED_MODELS) + ")"
        )
        return 2
    if args.input is None:
        parser.print_usage(sys.stderr)
        _print_error("the --input option is required")
        return 2

    path = DefaultPathManager().resolve(args.input)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        _print_error(f"input file not found: '{path}'")
        return 1
    except IsADirectoryError:
        _print_error(f"input path is a directory, not a file: '{path}'")
        return 1
    except PermissionError:
        _print_error(f"permission denied when reading: '{path}'")
        return 1
    except UnicodeDecodeError:
        _print_error(f"input file is not a valid text file: '{path}'")
        return 1
    except OSError as exc:
        _print_error(f"cannot read input file '{path}': {exc.strerror or exc}")
        return 1
    except ValueError as exc:
        _print_error(f"invalid matrix data in '{path}': {exc}")
        return 1

    service = DecompositionService.default()
    try:
        result = service.run(model, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        _print_error(f"{model} decomposition failed: {exc}")
        return 1

    print(f"Algorithm: {result.algorithm_name}")
    print("Input matrix (full precision):")
    print_array_full(A)
    print(f"Rank: {rank_of_matrix(A)}")
    print("Factors:")
    for label, factor in zip(result.factor_names, result.factors):
        print(f"{label} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    return 0


def main(argv=None):
    sys.exit(run(argv))


if __name__ == "__main__":
    main()
