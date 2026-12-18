"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys
from typing import List, Optional

from service import DecompositionService, DecompositionError
from utils.matrixFromFile import load_array, ALLOWED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE_TEXT = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser. Invalid arguments print usage and exit with code 2."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE_TEXT,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        epilog=(
            "--model: LU, QR, HR, GR or URV (default: run all algorithms)\n"
            "--input: path to a matrix TXT file (space- or comma-separated values, "
            "'#' comment lines and blank lines allowed)"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.strip().upper(),
        choices=list(ALLOWED_MODELS),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        help="path to the matrix data file",
    )
    return parser


def _report_error(category: str, message: str) -> None:
    """Print a clear error message to stderr."""
    sys.stderr.write(f"Error [{category}]: {message}\n")


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.input:
        parser.print_usage(sys.stderr)
        sys.stderr.write("main.py: error: the --input argument is required\n")
        return 2

    # Data loading
    try:
        matrix = load_array(args.input, args.model if args.model else "LU")
    except FileNotFoundError as exc:
        _report_error("FILE", str(exc))
        return 1
    except OSError as exc:
        _report_error("FILE", f"cannot read '{args.input}': {exc}")
        return 1
    except ValueError as exc:
        _report_error("FORMAT", str(exc))
        return 1

    service = DecompositionService()
    model_names = [args.model] if args.model else service.algorithm_names()

    rows, cols = matrix.shape
    print(f"Input matrix ({rows}x{cols}):")
    print_array(matrix)
    print()

    exit_code = 0
    for name in model_names:
        try:
            result = service.run(name, matrix)
        except KeyError as exc:
            _report_error("MODEL", str(exc))
            return 1
        except DecompositionError as exc:
            _report_error("COMPUTATION", f"{name}: {exc}")
            exit_code = 1
            continue

        algorithm = service.get_algorithm(name)
        print(f"Algorithm: {name} - {algorithm.description}")
        for factor_name, factor in result.factors.items():
            fr, fc = factor.shape
            print(f"{factor_name} ({fr}x{fc}):")
            print_array(factor)
        print(f"Verified: {'yes' if result.isVerified else 'no'}")
        print()

    rank = rank_of_matrix(matrix)
    print(f"Rank: {rank}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
