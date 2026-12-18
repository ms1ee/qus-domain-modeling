"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM: LU, QR, HR, GR, URV (default: LU)
FILE_PATH: matrix TXT file (default: matrix.txt in the default data directory)
"""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.default_path import DefaultDataPathManager
from utils.matrixFromFile import load_array, SUPPORTED_MODELS

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        sys.stderr.write(f"Usage: {USAGE}\n")
        sys.stderr.write(f"Algorithms: {', '.join(SUPPORTED_MODELS)}\n")
        sys.stderr.write("Run 'python main.py -h' for more information.\n")
        raise SystemExit(2)


def build_parser():
    parser = _UsageArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default="LU",
        metavar="ALGORITHM",
        help="Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="Path to the matrix data file (default: matrix.txt in the default data directory)",
    )
    return parser


def run(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model.upper()
    if model not in SUPPORTED_MODELS:
        parser.error(f"invalid algorithm '{args.model}' (choose from {', '.join(SUPPORTED_MODELS)})")

    path_manager = DefaultDataPathManager()
    input_path = path_manager.resolve(args.input)

    try:
        A = load_array(input_path, model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, A)
    except (ValueError, ArithmeticError) as exc:
        print(f"Error: decomposition failed: {exc}", file=sys.stderr)
        return 1
    except np.linalg.LinAlgError as exc:  # pragma: no cover - defensive
        print(f"Error: linear algebra failure: {exc}", file=sys.stderr)
        return 1

    print(f"Input file: {input_path}")
    print(f"Algorithm: {result.algorithmName}")
    print(f"Matrix A ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for label, matrix in result.matrices.items():
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank of A: {rank_of_matrix(A)}")
    print(f"Verification: {'PASSED' if result.isVerified else 'FAILED'}")
    return 0


def main():
    return run()


if __name__ == "__main__":
    sys.exit(main())
