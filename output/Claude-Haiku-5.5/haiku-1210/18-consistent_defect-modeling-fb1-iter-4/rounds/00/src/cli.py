"""Command-line interface: argument parsing, invocation and error reporting."""

import argparse
import sys
from typing import Optional, Sequence, TextIO

import numpy as np

from service import DecompositionService
from utils.auxiliary import print_array
from utils.data_path import DataPathManager
from utils.matrixFromFile import SUPPORTED_MODELS

USAGE_MESSAGE = "usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"


class ErrorReporter:
    """Prints usage instructions and clear error messages."""

    def __init__(self, usage_message: str = USAGE_MESSAGE):
        self.usage_message = usage_message
        self.error_message = ""

    def report_usage(self, stream: Optional[TextIO] = None) -> None:
        print(self.usage_message, file=stream or sys.stderr)

    def report_error(self, message: str, stream: Optional[TextIO] = None) -> None:
        self.error_message = message
        print(f"error: {message}", file=stream or sys.stderr)


class _ArgumentError(Exception):
    """Raised instead of letting argparse print and exit on invalid arguments."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # noqa: D401 - overrides argparse behaviour
        raise _ArgumentError(message)


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(
        self,
        service: Optional[DecompositionService] = None,
        path_manager: Optional[DataPathManager] = None,
        reporter: Optional[ErrorReporter] = None,
    ):
        self.service = service or DecompositionService()
        self.path_manager = path_manager or DataPathManager()
        self.reporter = reporter or ErrorReporter()
        self.model: Optional[str] = None
        self.input_file_path: Optional[str] = None

    def build_parser(self) -> argparse.ArgumentParser:
        parser = _Parser(
            prog="main.py",
            description="Matrix decomposition toolkit.",
            add_help=True,
        )
        parser.add_argument(
            "--model",
            type=str.upper,
            choices=list(SUPPORTED_MODELS),
            default=None,
            help="decomposition algorithm: LU, QR, HR, GR or URV",
        )
        parser.add_argument(
            "--input",
            dest="input_file_path",
            default=None,
            help="path to the matrix data file (space- or comma-separated)",
        )
        return parser

    def parse(self, argv: Optional[Sequence[str]] = None) -> bool:
        """Parse arguments; return False (after reporting) if they are invalid."""
        parser = self.build_parser()
        try:
            ns = parser.parse_args(argv)
        except _ArgumentError as exc:
            self.reporter.report_usage()
            self.reporter.report_error(str(exc))
            return False
        self.model = ns.model
        self.input_file_path = ns.input_file_path
        if self.model is None:
            self.reporter.report_usage()
            self.reporter.report_error("--model is required (one of LU, QR, HR, GR, URV)")
            return False
        return True

    def run(self, argv: Optional[Sequence[str]] = None) -> int:
        """Execute the toolkit; return a process exit status."""
        parser_ok_status = None
        try:
            if not self.parse(argv):
                return 2
        except SystemExit as exc:  # e.g. -h / --help
            parser_ok_status = exc.code if isinstance(exc.code, int) else 0
            return parser_ok_status

        path = self.input_file_path or self.path_manager.default_input_path()
        resolved = self.path_manager.resolve(path)

        try:
            result = self.service.decompose_file(self.model, resolved)
        except FileNotFoundError:
            self.reporter.report_error(f"input file not found: '{path}'")
            return 1
        except OSError as exc:
            reason = exc.strerror or str(exc)
            self.reporter.report_error(f"cannot read input file '{path}': {reason}")
            return 1
        except np.linalg.LinAlgError as exc:
            self.reporter.report_error(f"numerical failure in {self.model}: {exc}")
            return 1
        except ValueError as exc:
            self.reporter.report_error(f"invalid matrix data in '{path}': {exc}")
            return 1

        self._print_result(result)
        return 0

    @staticmethod
    def _print_result(result) -> None:
        print(f"Algorithm: {result.algorithm_name}")
        print(f"Computed at: {result.computed_at.isoformat(timespec='seconds')}")
        rows, cols = result.input_matrix.shape
        print(f"Input matrix A ({rows}x{cols}):")
        print_array(result.input_matrix)
        for label, arr in result.factors:
            r, c = arr.shape
            print(f"{label} ({r}x{c}):")
            print_array(arr)
        print(f"Rank of A: {result.rank}")
