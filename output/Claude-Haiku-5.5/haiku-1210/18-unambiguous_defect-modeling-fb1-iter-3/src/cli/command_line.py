"""Command-line interface for the matrix decomposition toolkit."""

import argparse

from cli.error_handler import ErrorHandler
from service.decomposition_service import create_default_service
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import DataManager, load_array


class _UsageError(Exception):
    """Raised instead of argparse's default exit on invalid arguments."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


class CommandLineInterface:
    """Parses arguments and runs the requested decompositions."""

    def __init__(self, service=None, data_manager=None, error_handler=None):
        self.service = service or create_default_service()
        self.data_manager = data_manager or DataManager()
        self.error_handler = error_handler or ErrorHandler()

        self._parser = _Parser(prog="main.py", add_help=False)
        self._parser.add_argument("--model", default=None)
        self._parser.add_argument("--input", default=None)
        self._parser.add_argument("-h", "--help", action="store_true")

    def run(self, argv):
        """Run the CLI with the given argument list. Returns a process exit code."""
        try:
            args = self._parser.parse_args(argv)
        except _UsageError as exc:
            self.error_handler.report_usage(str(exc))
            return 2

        if args.help:
            print(self.error_handler.usage_text)
            return 0

        model = None
        if args.model is not None:
            model = args.model.strip().upper()
            if not self.service.has_algorithm(model):
                self.error_handler.report_usage(
                    f"unsupported algorithm '{args.model}'"
                )
                return 2

        path = self.data_manager.resolve_path(args.input)
        try:
            A = load_array(path, model)
        except (OSError, ValueError) as exc:
            self.error_handler.report_file_error(path, exc)
            return 1

        print(f"Input file: {path}")
        print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
        print(f"Rank: {rank_of_matrix(A)}")
        print()

        codes = [model] if model is not None else self.service.algorithm_codes()
        all_ok = True
        for code in codes:
            algorithm = self.service.get_algorithm(code)
            result = self.service.decompose(code, A)
            print(f"=== {algorithm.code}: {algorithm.name} ===")
            if not result.success:
                all_ok = False
                print(f"Decomposition failed: {result.error_message}")
            else:
                for label, matrix in result.factors:
                    print(f"{label} =")
                    print_array(matrix)
            print()

        return 0 if all_ok else 1
