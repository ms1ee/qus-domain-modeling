"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

If --model is omitted, all supported algorithms are run.
If --input is omitted, the default storage path (data/matrix.txt) is used.
"""

import argparse
import sys

from data_manager import DataManager
from decomposition_service import DecompositionService
from utils.auxiliary import print_array

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"
DESCRIPTION = "Matrix decomposition toolkit: LU, QR, HR, GR and URV decompositions."


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n")
        sys.stderr.write(f"Usage: {USAGE}\n")
        sys.stderr.write("Run 'python main.py -h' for more information.\n")
        sys.exit(2)


def build_parser(service: DecompositionService) -> argparse.ArgumentParser:
    parser = _UsageArgumentParser(
        prog="main.py",
        usage=USAGE,
        description=DESCRIPTION,
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        metavar="ALGORITHM",
        help="decomposition algorithm: " + ", ".join(service.supported_algorithms)
             + " (default: run all)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space-separated values; '#' lines are comments)",
    )
    return parser


def _print_result(result) -> None:
    print(f"=== {result.algorithm_name} ===")
    print(f"Rank: {result.rank}")
    for name, matrix in result.matrices.items():
        print(f"{name}:")
        print_array(matrix)
    print()


def main(argv=None) -> int:
    service = DecompositionService()
    parser = build_parser(service)
    args = parser.parse_args(argv)

    if args.model is not None and args.model.upper() not in service.supported_algorithms:
        parser.error(
            f"invalid model '{args.model}' (choose from {', '.join(service.supported_algorithms)})"
        )

    data_manager = DataManager()
    input_path = data_manager.resolve_path(args.input)
    models = [args.model.upper()] if args.model else service.supported_algorithms

    exit_code = 0
    for model in models:
        try:
            matrix = data_manager.load_matrix(model, input_path)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print(f"Usage: {USAGE}", file=sys.stderr)
            return 1
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            result = service.run(model, matrix)
        except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:  # noqa: F821
            print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
            exit_code = 1
            continue

        _print_result(result)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
