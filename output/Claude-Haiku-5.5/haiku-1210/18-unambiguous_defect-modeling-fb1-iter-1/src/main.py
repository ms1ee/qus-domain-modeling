"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  one of LU, QR, HR, GR, URV (optional; default: run all algorithms)
    --input  path to a matrix data file (required)
"""

import argparse
import sys

from model.decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix  # noqa: F401 (re-exported helpers)
from utils.data_manager import DataManager
from utils.error_handler import ErrorHandler
from utils.matrixFromFile import load_array


def build_parser(service: DecompositionService) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=None,
        choices=service.supported_algorithm_codes,
        metavar="ALGORITHM",
        help="decomposition algorithm: " + ", ".join(service.supported_algorithm_codes)
             + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (required)",
    )
    return parser


def _print_result(service: DecompositionService, result) -> None:
    algorithm = service.get_algorithm(result.algorithm_code)
    print(f"=== {algorithm.code}: {algorithm.name} ===")
    for name in algorithm.factor_names:
        print(f"{name} =")
        print_array(result.factors[name])
        print()
    print(f"rank = {result.rank}")
    print(f"max reconstruction error = {result.residual:.2e}")
    print()


def run(argv=None) -> int:
    service = DecompositionService()
    parser = build_parser(service)
    usage = parser.format_usage()

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse has already printed usage / help; propagate its code.
        return exc.code if isinstance(exc.code, int) else 0

    if not args.input:
        ErrorHandler(
            "missing required argument --input FILE_PATH",
            usage + f"Run 'python {parser.prog} --help' for more information.\n",
        ).report()
        return 2

    codes = [args.model] if args.model else service.supported_algorithm_codes

    try:
        data_manager = DataManager()
        path = data_manager.resolve_path(args.input)
        for code in codes:
            A = load_array(path, code)
            result = service.decompose(code, A)
            _print_result(service, result)
    except (OSError, ValueError) as exc:
        ErrorHandler(str(exc), usage).report()
        return 1
    except Exception as exc:  # unexpected numerical or runtime problems
        ErrorHandler(f"{type(exc).__name__}: {exc}", usage).report()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(run())
