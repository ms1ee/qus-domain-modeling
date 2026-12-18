"""Command-line interface for the Matrix Decomposition Toolkit."""
import argparse
import sys
from typing import List, Optional

import numpy as np

from data_manager import DataManager
from service import DecompositionService, UnknownAlgorithmError
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE_TEXT = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR or URV\n"
    "                      (optional; if omitted, all algorithms are run)\n"
    "  --input FILE_PATH   matrix data file (optional; if omitted, the file\n"
    "                      'matrix.txt' in the default storage path is used)\n"
    "  -h, --help          show this usage message and exit\n"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class _ArgumentParser(argparse.ArgumentParser):
    """Argument parser that raises UsageError instead of exiting."""

    def error(self, message):
        raise UsageError(message)


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(self, service: Optional[DecompositionService] = None,
                 dataManager: Optional[DataManager] = None):
        self.service = service if service is not None else DecompositionService()
        self.dataManager = dataManager if dataManager is not None else DataManager()
        self.modelArgument: Optional[str] = None
        self.inputArgument: Optional[str] = None

    def _build_parser(self) -> argparse.ArgumentParser:
        parser = _ArgumentParser(prog="main.py", add_help=False)
        parser.add_argument("--model", type=str.upper, default=None,
                            choices=list(SUPPORTED_MODELS),
                            help="decomposition algorithm (LU, QR, HR, GR, URV)")
        parser.add_argument("--input", default=None,
                            help="matrix data file path")
        parser.add_argument("-h", "--help", action="store_true",
                            help="show usage and exit")
        return parser

    @staticmethod
    def _print_usage_error(message: str) -> None:
        sys.stderr.write(USAGE_TEXT)
        sys.stderr.write(f"Error: invalid arguments: {message}\n")

    @staticmethod
    def _print_error(message: str) -> None:
        sys.stderr.write(f"Error: {message}\n")

    def run(self, argv: List[str]) -> int:
        parser = self._build_parser()
        try:
            args = parser.parse_args(argv)
        except UsageError as exc:
            self._print_usage_error(str(exc))
            return 2

        if args.help:
            sys.stdout.write(USAGE_TEXT)
            return 0

        self.modelArgument = args.model
        self.inputArgument = args.input

        if args.model is not None:
            codes = [args.model]
        else:
            codes = list(self.service.algorithmCodes())

        input_path = (args.input if args.input is not None
                      else self.dataManager.default_input_path())

        rank_printed = False
        failures = 0
        for code in codes:
            try:
                matrix = load_array(input_path, code)
            except (OSError, ValueError) as exc:
                self._print_error(str(exc))
                failures += 1
                continue

            if not rank_printed:
                print(f"Matrix size: {matrix.shape[0]} x {matrix.shape[1]}")
                print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
                print()
                rank_printed = True

            try:
                result = self.service.decompose(code, matrix)
            except (UnknownAlgorithmError, ValueError, np.linalg.LinAlgError) as exc:
                self._print_error(f"{code} decomposition failed: {exc}")
                failures += 1
                continue

            self._print_result(result)

        return 0 if failures == 0 else 1

    @staticmethod
    def _print_result(result) -> None:
        print("=" * 60)
        print(f"{result.algorithmCode}: {result.algorithmName}")
        print("=" * 60)
        for name, factor in result.factor_items():
            print(f"{name} ({factor.shape[0]} x {factor.shape[1]}):")
            print_array(factor)
            print()
        status = "PASSED" if result.isVerified else "FAILED"
        print(f"Verification: {status} (max residual {result.residual:.3e})")
        print()
