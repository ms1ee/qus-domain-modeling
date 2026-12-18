"""Command-line interface for the Matrix Decomposition Toolkit."""
import argparse
import sys
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from data_manager import DataManager
from decomposition import ALGORITHMS, decompose
from output_formatter import OutputFormatter
from utils.matrixFromFile import SUPPORTED_MODELS, load_array


USAGE_TEMPLATE = (
    "usage: {prog} [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm, one of: {models}\n"
    "  --input  path to a TXT matrix file (values separated by spaces, tabs,\n"
    "           commas or semicolons; lines starting with '#' are comments)"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class _ArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises UsageError instead of exiting."""

    def error(self, message):  # type: ignore[override]
        raise UsageError(message)


@dataclass
class CommandLineArguments:
    model: Optional[str]
    input: Optional[str]


@dataclass
class ErrorReport:
    message: str
    exceptionType: str


class CommandLineInterface:
    """Parses command-line arguments and runs the requested decomposition."""

    def __init__(self, programName: str = "main.py"):
        self.programName = programName

    # ------------------------------------------------------------------ usage
    def usage_text(self) -> str:
        return USAGE_TEMPLATE.format(
            prog=self.programName, models=", ".join(SUPPORTED_MODELS)
        )

    def print_usage_error(self, message: str) -> None:
        print(self.usage_text(), file=sys.stderr)
        print(f"Error: {message}", file=sys.stderr)

    def report_error(self, error: Exception) -> ErrorReport:
        report = ErrorReport(message=str(error), exceptionType=type(error).__name__)
        print(f"Error ({report.exceptionType}): {report.message}", file=sys.stderr)
        return report

    # ---------------------------------------------------------------- parsing
    def _build_parser(self) -> argparse.ArgumentParser:
        parser = _ArgumentParser(
            prog=self.programName,
            description="Matrix decomposition toolkit.",
            add_help=False,
        )
        parser.add_argument(
            "-h", "--help", action="help",
            help="show this help message and exit",
        )
        parser.add_argument(
            "--model", metavar="ALGORITHM", default=None,
            help="decomposition algorithm: " + ", ".join(SUPPORTED_MODELS),
        )
        parser.add_argument(
            "--input", metavar="FILE_PATH", default=None,
            help="matrix data file path",
        )
        return parser

    def parse(self, argv: List[str]) -> CommandLineArguments:
        parser = self._build_parser()
        ns = parser.parse_args(argv)
        model = ns.model.upper() if ns.model is not None else None
        if model is None:
            raise UsageError("the --model argument is required")
        if model not in SUPPORTED_MODELS:
            raise UsageError(
                f"invalid model '{ns.model}' (choose from {', '.join(SUPPORTED_MODELS)})"
            )
        return CommandLineArguments(model=model, input=ns.input)

    # ------------------------------------------------------------------- run
    def run(self, argv: List[str]) -> int:
        try:
            args = self.parse(argv)
        except UsageError as e:
            self.print_usage_error(e.message)
            return 2
        except SystemExit as e:  # e.g. -h/--help
            code = e.code
            return code if isinstance(code, int) else 0

        if args.model not in ALGORITHMS:
            self.print_usage_error(f"unsupported model '{args.model}'")
            return 2

        data_manager = DataManager()
        path = data_manager.resolve_input(args.input)

        try:
            matrix = load_array(path, args.model)
        except (OSError, ValueError) as e:
            self.report_error(e)
            return 1

        try:
            result = decompose(args.model, matrix)
        except (ValueError, np.linalg.LinAlgError) as e:
            self.report_error(e)
            return 1

        OutputFormatter().print_result(result)
        return 0
