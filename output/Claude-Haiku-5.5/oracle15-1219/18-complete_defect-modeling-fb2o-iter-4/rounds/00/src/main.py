import argparse
import sys

import numpy as np

from service.decomposition_service import DecompositionService, SUPPORTED_ALGORITHMS
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_config import DataStorageConfig


USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR or URV\n"
    "                      (optional; if omitted, all algorithms are run)\n"
    "  --input FILE_PATH   matrix data file (optional; default: "
    "<default data path>/matrix.txt)"
)


class _CommandParser(argparse.ArgumentParser):
    """Argument parser that prints the full usage instructions on errors."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _CommandParser(
        prog="main.py",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=list(SUPPORTED_ALGORITHMS),
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        dest="input_path",
        type=str,
        default=None,
        help="path to the matrix data file (TXT)",
    )
    return parser


def _print_matrix(label, matrix):
    print(label)
    print_array(matrix)
    print()


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    config = DataStorageConfig()
    input_path = args.input_path or config.get_default_file_path()

    # Model used for loading. Without --model, the least restrictive loader is used
    # and each algorithm is attempted individually.
    load_model = args.model if args.model else "URV"

    try:
        A = load_array(input_path, load_model)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"Error: {exc}\n{USAGE}\n")
        return 1

    service = DecompositionService()

    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")
    print()
    _print_matrix("Input matrix A:", A)

    algorithms = [args.model] if args.model else service.supportedAlgorithmNames
    status = 0

    for name in algorithms:
        print(f"=== {name} decomposition ===")
        try:
            result = service.decompose(name, A)
        except (ValueError, np.linalg.LinAlgError) as exc:
            sys.stderr.write(f"Error: {name} decomposition failed: {exc}\n")
            status = 1
            print()
            continue

        for factor_name, factor in zip(result.factorNames, result.factors):
            _print_matrix(f"{factor_name}:", factor)

        if name == "LU":
            print("(PA = LU, where P is the permutation matrix)")
            print()

    return status


if __name__ == "__main__":
    sys.exit(main())
