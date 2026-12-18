"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
If --model is omitted, all algorithms are executed.
If --input is omitted, the default storage file is used.
"""

import argparse
import os
import sys

# Allow running as `python src/main.py` or `python main.py` from inside src/.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from service.decomposition_service import (  # noqa: E402
    SUPPORTED_ALGORITHMS,
    DecompositionService,
)
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.matrixFromFile import (  # noqa: E402
    DEFAULT_INPUT_FILE_NAME,
    default_storage_path,
    load_array,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Decomposition algorithm: " + ", ".join(SUPPORTED_ALGORITHMS)
        + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        dest="input_file",
        help="Path to the matrix data file (default: "
        + os.path.join(default_storage_path(), DEFAULT_INPUT_FILE_NAME) + ")",
    )
    return parser


def usage_error(parser: argparse.ArgumentParser, message: str) -> int:
    parser.print_usage(sys.stderr)
    print(f"error: {message}", file=sys.stderr)
    print(
        f"Supported algorithms: {', '.join(SUPPORTED_ALGORITHMS)}",
        file=sys.stderr,
    )
    return 2


def run_algorithm(service: DecompositionService, name: str, matrix) -> bool:
    """Run one algorithm and print its factors. Returns True on success."""
    print(f"=== {name} decomposition ===")
    try:
        result = service.decompose(name, matrix)
    except (ValueError, ArithmeticError, FileNotFoundError) as exc:
        print(f"Error: {name} failed: {exc}", file=sys.stderr)
        return False
    for factor_name, factor in result.factors.items():
        print(f"{factor_name} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
        print()
    return True


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    model = None
    if args.model is not None:
        model = args.model.strip().upper()
        if model not in SUPPORTED_ALGORITHMS:
            return usage_error(
                parser,
                f"invalid algorithm '{args.model}'",
            )

    input_path = args.input_file
    if input_path is None:
        input_path = os.path.join(default_storage_path(), DEFAULT_INPUT_FILE_NAME)

    try:
        matrix = load_array(input_path, model if model else SUPPORTED_ALGORITHMS[0])
    except (FileNotFoundError, IsADirectoryError, PermissionError) as exc:
        print(f"Error: cannot open input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    algorithms = [model] if model else list(SUPPORTED_ALGORITHMS)

    print("=== Input matrix (full precision) ===")
    print_array(matrix, precision=None)
    print()

    all_ok = True
    for name in algorithms:
        if not run_algorithm(service, name, matrix):
            all_ok = False

    print("=== Rank ===")
    rank = rank_of_matrix(matrix)
    print(f"Rank: {rank}")
    print(f"Rank of input matrix (full precision values above)")

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
