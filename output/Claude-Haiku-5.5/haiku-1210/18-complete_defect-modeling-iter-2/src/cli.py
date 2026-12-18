import argparse
import sys

import numpy as np

from service.decomposition_service import DecompositionService, create_default_service
from utils.data_manager import DataManager
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "                      (optional; if omitted, all algorithms are run)\n"
    "  --input FILE_PATH   TXT file containing the matrix\n"
    "                      (optional; if omitted, the default data path is used)"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class _UsageArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises UsageError instead of exiting the process."""

    def error(self, message):
        raise UsageError(message)


class CommandLineInterface:
    def __init__(self, service=None, data_manager=None):
        self.service: DecompositionService = service or create_default_service()
        self.data_manager: DataManager = data_manager or DataManager()
        self.modelArgument = None
        self.inputFilePath = None

    def build_parser(self):
        parser = _UsageArgumentParser(
            prog="main.py",
            description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        )
        parser.add_argument(
            "--model",
            type=str.upper,
            choices=SUPPORTED_MODELS,
            default=None,
            metavar="ALGORITHM",
            help="decomposition algorithm: LU, QR, HR, GR or URV",
        )
        parser.add_argument(
            "--input",
            default=None,
            metavar="FILE_PATH",
            help="path to the matrix data file (TXT)",
        )
        return parser

    def run(self, argv=None):
        """Parse arguments, load the matrix, run algorithms and print results.

        Returns the process exit code.
        """
        parser = self.build_parser()
        try:
            args = parser.parse_args(argv)
        except UsageError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print(USAGE, file=sys.stderr)
            return 2

        self.modelArgument = args.model
        self.inputFilePath = args.input

        try:
            path = self.data_manager.resolve_path(self.inputFilePath)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            print(USAGE, file=sys.stderr)
            return 2

        # When no model is given the matrix is loaded with the most permissive
        # rules; algorithm-specific requirements are checked during decomposition.
        load_model = args.model if args.model else "URV"
        try:
            A = load_array(path, load_model)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except (ValueError, OSError) as exc:
            print(f"Error: could not read matrix file '{path}': {exc}", file=sys.stderr)
            return 1

        print(f"Input file: {path}")
        print(f"Input matrix: {A.shape[0]} x {A.shape[1]}")
        print(f"Rank: {rank_of_matrix(A)}")
        print("Input matrix values:")
        print_array(A)

        names = [args.model] if args.model else self.service.available_algorithms()
        failures = 0
        for name in names:
            try:
                result = self.service.decompose(name, A)
            except (ValueError, np.linalg.LinAlgError) as exc:
                failures += 1
                print(f"\n[{name}] failed: {exc}", file=sys.stderr)
                continue

            print(f"\n--- {result.algorithm_name} decomposition "
                  f"({result.computation_time_ms} ms) ---")
            for label, matrix in result.components:
                print(f"{label} =")
                print_array(matrix)

        return 1 if failures else 0
