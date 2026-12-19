"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from service.decomposition_service import DecompositionService
from utils.matrixFromFile import load_array, MatrixFileError, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_storage import DataStorageManager


USAGE_MESSAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model ALGORITHM   decomposition algorithm: {', '.join(SUPPORTED_MODELS)}\n"
    "  --input FILE_PATH   matrix TXT file (lines starting with '#' are comments;\n"
    "                      a relative name is also searched in the default data directory)"
)


class UsageError(Exception):
    """Raised for invalid command-line parameters."""


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


class ErrorHandler:
    """Reports usage problems and runtime errors to the user."""

    def __init__(self, usage_message=USAGE_MESSAGE):
        self.usage_message = usage_message

    def report_usage(self, reason=None):
        if reason:
            print(f"Invalid parameters: {reason}", file=sys.stderr)
        print(self.usage_message, file=sys.stderr)

    def report_error(self, message):
        print(f"Error: {message}", file=sys.stderr)


class CommandLineInterface:
    """Parses arguments, invokes the decomposition service, and prints results."""

    def __init__(self, argv=None, service=None, storage=None, error_handler=None):
        self.argv = argv if argv is not None else sys.argv[1:]
        self.service = service or DecompositionService()
        self.storage = storage or DataStorageManager()
        self.error_handler = error_handler or ErrorHandler()
        self.model_argument = None
        self.input_file_path = None

    def _build_parser(self):
        parser = _ArgumentParser(prog="main.py", add_help=True, usage=USAGE_MESSAGE)
        parser.add_argument("--model", dest="model", default=None)
        parser.add_argument("--input", dest="input", default=None)
        return parser

    def parse_arguments(self):
        parser = self._build_parser()
        args = parser.parse_args(self.argv)
        self.model_argument = args.model
        self.input_file_path = args.input

        if self.model_argument is None:
            raise UsageError("--model is required")
        if self.model_argument.upper() not in SUPPORTED_MODELS:
            raise UsageError(
                f"unknown model '{self.model_argument}' "
                f"(expected one of: {', '.join(SUPPORTED_MODELS)})"
            )
        if self.input_file_path is None:
            raise UsageError("--input is required")
        return args

    def run(self):
        try:
            self.parse_arguments()
        except UsageError as exc:
            self.error_handler.report_usage(str(exc))
            return 2

        model = self.model_argument.upper()

        try:
            resolved_path = self.storage.resolve(self.input_file_path)
            A = load_array(resolved_path, model)
        except (MatrixFileError, OSError) as exc:
            self.error_handler.report_error(str(exc))
            return 1

        try:
            result = self.service.decompose(model, A)
        except (ValueError, np.linalg.LinAlgError) as exc:  # noqa: F821
            self.error_handler.report_error(str(exc))
            return 1

        self._print_result(result, A, resolved_path)
        return 0

    def _print_result(self, result, A, path):
        m, n = A.shape
        print(f"Algorithm: {result.algorithm_name}")
        print(f"Input: {path} (size {m}x{n})")
        for name, factor in zip(result.factor_names, result.factors):
            print(f"{name} ({factor.shape[0]}x{factor.shape[1]}):")
            print_array(factor)
        print(f"Rank: {rank_of_matrix(A)}")
        print(f"Verified: {'yes' if result.is_verified else 'no'}")


def main(argv=None):
    cli = CommandLineInterface(argv=argv)
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
