"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

import numpy as np

from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_storage import DataStorageManager
from utils.matrixFromFile import load_array, SUPPORTED_MODELS

PROGRAM_NAME = "main.py"
DEFAULT_MODEL = "LU"
USAGE_INSTRUCTIONS = (
    f"Usage: python {PROGRAM_NAME} [--model {{{','.join(SUPPORTED_MODELS)}}}] [--input FILE_PATH]"
)


class CommandLineInterface:
    """Parses command-line arguments and runs the requested decomposition."""

    def __init__(self, program_name=PROGRAM_NAME):
        self.program_name = program_name
        self.service = DecompositionService()
        self.data_manager = DataStorageManager()

    def build_parser(self):
        parser = argparse.ArgumentParser(
            prog=self.program_name,
            description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        )
        parser.add_argument(
            "--model",
            type=str.upper,
            choices=list(SUPPORTED_MODELS),
            default=DEFAULT_MODEL,
            help="decomposition algorithm (default: %(default)s)",
        )
        parser.add_argument(
            "--input",
            dest="input_path",
            default=None,
            metavar="FILE_PATH",
            help="matrix data file (default: data storage path)",
        )
        return parser

    def run(self, argv=None):
        parser = self.build_parser()
        args = parser.parse_args(argv)  # invalid parameters: argparse prints usage and exits

        model = args.model
        input_path = args.input_path or self.data_manager.default_file_path()

        try:
            matrix = load_array(input_path, model)
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print(USAGE_INSTRUCTIONS, file=sys.stderr)
            return 1

        try:
            result = self.service.decompose(model, matrix)
        except (ValueError, np.linalg.LinAlgError) as exc:
            print(f"Error: decomposition failed: {exc}", file=sys.stderr)
            return 1

        print(f"Algorithm: {result.algorithm_name}")
        for label, factor in result.factors:
            print(f"{label}:")
            print_array(factor)
        print(f"Verified: {'yes' if result.is_verified else 'no'}")
        print(f"Rank: {rank_of_matrix(matrix)}")
        return 0


def main(argv=None):
    return CommandLineInterface().run(argv)


if __name__ == "__main__":
    sys.exit(main())
