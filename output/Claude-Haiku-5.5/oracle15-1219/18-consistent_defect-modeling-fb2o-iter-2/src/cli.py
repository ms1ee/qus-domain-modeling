"""Command-line interface for the Matrix Decomposition Toolkit."""
import argparse
import sys

import numpy as np

from service.decomposition_service import DecompositionService, SUPPORTED_ALGORITHMS
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix
from utils.storage import DataStorageManager
from utils.error_handler import ErrorHandler


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def __init__(self, usage_message, **kwargs):
        super().__init__(add_help=True, **kwargs)
        self._usage_message = usage_message

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n")
        sys.stderr.write(self._usage_message + "\n")
        sys.exit(2)


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(self):
        self.model = None
        self.inputPath = None
        self.error_handler = ErrorHandler()
        self.service = DecompositionService()
        self.storage = DataStorageManager()

    def _build_parser(self):
        parser = _UsageArgumentParser(
            usage_message=self.error_handler.usage_message,
            prog="python main.py",
            description="Matrix decomposition toolkit.",
        )
        parser.add_argument(
            "--model",
            type=str.upper,
            choices=SUPPORTED_ALGORITHMS,
            default=None,
            help="Decomposition algorithm: LU, QR, HR, GR or URV",
        )
        parser.add_argument(
            "--input",
            dest="input_path",
            type=str,
            default=None,
            help="Path to the matrix data file (default: data storage path)",
        )
        return parser

    def run(self, argv):
        parser = self._build_parser()
        args = parser.parse_args(argv)

        if args.model is None:
            sys.stderr.write("Error: --model is required.\n")
            sys.stderr.write(self.error_handler.usage_message + "\n")
            return 2

        self.model = args.model
        self.inputPath = self.storage.resolve_path(args.input_path)

        try:
            matrix = load_array(self.inputPath, self.model)
            result = self.service.decompose(self.model, matrix)
        except OSError as exc:
            return self._report(f"Cannot read file '{self.inputPath}': {exc.strerror or exc}")
        except ValueError as exc:
            return self._report(str(exc))
        except np.linalg.LinAlgError as exc:
            return self._report(f"Linear algebra error: {exc}")

        self._print_result(result, matrix)
        return 0

    def _report(self, message):
        sys.stderr.write(self.error_handler.format_error(message) + "\n")
        return 1

    @staticmethod
    def _print_result(result, matrix):
        print(f"Algorithm: {result.algorithm_code} ({result.algorithm_name})")
        for label, factor in result.factors:
            print(f"{label}:")
            print_array(factor)
        print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
