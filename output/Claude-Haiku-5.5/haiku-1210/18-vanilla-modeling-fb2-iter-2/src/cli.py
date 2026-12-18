"""Command-line interface for the matrix decomposition toolkit."""

import argparse

from decomposition_service import DecompositionService
from data_manager import DataManager
from formatter import MatrixFormatter
from error_handler import ErrorHandler
from utils.auxiliary import format_array


class _ArgumentError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(message)


class CommandLineInterface:
    def __init__(self, service=None, data_manager=None, formatter=None, error_handler=None):
        self.service = service or DecompositionService()
        self.data_manager = data_manager or DataManager()
        self.formatter = formatter or MatrixFormatter()
        self.error_handler = error_handler or ErrorHandler()

    def parse_args(self, argv):
        parser = _Parser(prog="main.py", add_help=False)
        parser.add_argument("--model", default=None)
        parser.add_argument("--input", default=None)
        parser.add_argument("-h", "--help", action="store_true")
        return parser.parse_args(argv)

    def run(self, argv):
        try:
            opts = self.parse_args(argv)
        except _ArgumentError as exc:
            self.error_handler.report_usage(str(exc))
            return 2

        if opts.help:
            print(self.error_handler.usage())
            return 0

        model = None
        if opts.model is not None:
            model = opts.model.strip().upper()
            if model not in self.service.available_models():
                self.error_handler.report_usage(
                    f"invalid model '{opts.model}'")
                return 2

        path = self.data_manager.resolve_path(opts.input)
        try:
            A = self.data_manager.load(path, model or "URV")
        except (OSError, ValueError) as exc:
            self.error_handler.report_file_error(path, exc)
            return 1

        print(f"Input matrix ({A.shape[0]} x {A.shape[1]}):")
        self.formatter.show(A)
        print(f"Rank: {self.service.rank(A)}")

        models = [model] if model else self.service.available_models()
        exit_code = 0
        for name in models:
            print(f"\n=== {name} decomposition ===")
            try:
                result = self.service.decompose(name, A)
            except ValueError as exc:
                self.error_handler.report_error(f"{name}: {exc}")
                exit_code = 1
                continue
            for label, mat in result.factor_items():
                print(f"{label} ({mat.shape[0]} x {mat.shape[1]}):")
                self.formatter.show(mat)
            status = "PASSED" if result.isVerified else "FAILED"
            print(f"Verification: {status} (residual {result.residual:.2e})")
            if not result.isVerified:
                exit_code = 1
        return exit_code
