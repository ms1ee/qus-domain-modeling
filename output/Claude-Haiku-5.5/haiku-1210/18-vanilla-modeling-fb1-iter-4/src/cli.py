"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.data_manager import DataManager
from utils.error_handler import ErrorHandler
from utils.matrixFromFile import SUPPORTED_MODELS


class _ArgumentError(Exception):
    """Raised instead of exiting when argument parsing fails."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(message)


class CommandLineInterface:
    """Parses arguments, invokes the decomposition service, and prints results."""

    def __init__(self):
        self.model_argument = None
        self.input_path_argument = None
        self.error_handler = ErrorHandler()
        self.service = DecompositionService()
        self.data_manager = DataManager()

    def _build_parser(self):
        parser = _Parser(prog="main.py", add_help=False)
        parser.add_argument("--model", default=None)
        parser.add_argument("--input", dest="input_path", default=None)
        parser.add_argument("-h", "--help", action="store_true")
        return parser

    def run(self, argv=None):
        if argv is None:
            argv = sys.argv[1:]

        try:
            args = self._build_parser().parse_args(argv)
        except _ArgumentError as exc:
            self.error_handler.report_with_usage(str(exc))
            return 2

        if args.help:
            print(self.error_handler.usage_message)
            return 0

        self.model_argument = args.model
        self.input_path_argument = args.input_path

        if self.model_argument is None:
            self.error_handler.report_with_usage(
                "--model is required (choose one of " + ", ".join(SUPPORTED_MODELS) + ")")
            return 2
        model = self.model_argument.strip().upper()
        if model not in self.service.supported_models:
            self.error_handler.report_with_usage(
                f"invalid model '{self.model_argument}'")
            return 2

        input_path = self.data_manager.resolve_path(self.input_path_argument)

        try:
            A = self.data_manager.load(model, input_path)
        except FileNotFoundError:
            self.error_handler.report(f"input file not found: '{input_path}'")
            return 1
        except IsADirectoryError:
            self.error_handler.report(f"input path is a directory: '{input_path}'")
            return 1
        except PermissionError:
            self.error_handler.report(f"permission denied reading: '{input_path}'")
            return 1
        except UnicodeDecodeError:
            self.error_handler.report(f"input file is not a valid text file: '{input_path}'")
            return 1
        except OSError as exc:
            self.error_handler.report(f"cannot read '{input_path}': {exc}")
            return 1
        except ValueError as exc:
            self.error_handler.report(f"invalid matrix data in '{input_path}': {exc}")
            return 1

        try:
            result = self.service.decompose(model, A)
        except (ValueError, ArithmeticError) as exc:
            self.error_handler.report(f"{model} decomposition failed: {exc}")
            return 1

        self._print_result(A, result)
        return 0

    @staticmethod
    def _print_result(A, result):
        rows, cols = A.shape
        print(f"Algorithm: {result.algorithm_name}")
        print(f"Input matrix ({rows}x{cols}):")
        print_array(A)
        for name, array in result.factors:
            print(f"{name} ({array.shape[0]}x{array.shape[1]}):")
            print_array(array)
        print(f"Rank: {result.rank}")
        print(f"Verified: {'yes' if result.is_verified else 'no'}")
