"""Command-line entry point for the matrix decomposition toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import VALID_MODELS, default_storage_path, load_array

USAGE = "python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=lambda s: s.upper(),
        choices=VALID_MODELS,
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV); "
             "runs all algorithms when omitted",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        default=None,
        metavar="FILE_PATH",
        help="matrix data file (space- or comma-separated); "
             "defaults to the standard storage path",
    )
    return parser


def run(args, out=sys.stdout, err=sys.stderr):
    service = DecompositionService()
    input_path = args.input_path if args.input_path else default_storage_path()
    load_model = args.model if args.model else "LU"

    try:
        A = load_array(input_path, load_model)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=err)
        return 1

    codes = [args.model] if args.model else service.codes()

    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):", file=out)
    print_array(A)
    print(f"Rank of input matrix: {rank_of_matrix(A)}", file=out)

    for index, code in enumerate(codes):
        try:
            result = service.run(code, A)
        except (ValueError, RuntimeError, ArithmeticError) as exc:
            print(f"Error: {code} decomposition failed: {exc}", file=err)
            return 1
        except Exception as exc:  # numerical linear algebra errors
            print(f"Error: {code} decomposition failed: {exc}", file=err)
            return 1

        print("", file=out)
        print(f"=== {result.algorithmName} ({code}) ===", file=out)
        for label, M in result.matrices:
            print(f"{label}:", file=out)
            print_array(M)
        print(f"Rank: {result.rank}", file=out)
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
