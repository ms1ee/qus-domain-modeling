"""Command-line interface for the Matrix Decomposition Toolkit."""
import os
import sys

import numpy as np

from service import DecompositionService
from utils.matrixFromFile import (
    load_array,
    SUPPORTED_MODELS,
    DEFAULT_INPUT_FILE,
)
from utils.auxiliary import print_array, rank_of_matrix

DEFAULT_MODEL = "LU"

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "\n"
    "Options:\n"
    "  --model ALGORITHM   Decomposition algorithm: "
    + ", ".join(SUPPORTED_MODELS)
    + " (default: "
    + DEFAULT_MODEL
    + ")\n"
    "  --input FILE_PATH   Matrix data file (TXT). Lines starting with '#' are\n"
    "                      comments and blank lines are ignored.\n"
    "                      Relative paths are also searched in the default data\n"
    "                      directory (data/). Default: " + DEFAULT_INPUT_FILE + "\n"
    "  -h, --help          Show this usage message\n"
)


class UsageMessage:
    """Usage instructions shown to the user."""

    def __init__(self, text=USAGE_TEXT):
        self.text = text

    def show(self, stream=None):
        print(self.text, file=stream or sys.stdout)


class ErrorReport:
    """Error information reported to the user."""

    def __init__(self, error_code, message):
        self.error_code = error_code
        self.message = message

    def show(self):
        print(f"Error [{self.error_code}]: {self.message}", file=sys.stderr)


class ArgumentParser:
    """Parses raw command-line arguments into model name and input path."""

    def __init__(self, raw_arguments):
        self.raw_arguments = list(raw_arguments)
        self.model_name = None
        self.input_file_path = None
        self.show_help = False
        self.is_valid = True
        self.error_report = None
        self._parse()

    def _invalid(self, message):
        self.is_valid = False
        if self.error_report is None:
            self.error_report = ErrorReport("INVALID_ARGUMENT", message)

    def _parse(self):
        args = self.raw_arguments
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in ("-h", "--help"):
                self.show_help = True
                i += 1
                continue
            name, eq, value = arg.partition("=")
            if name not in ("--model", "--input"):
                self._invalid(f"unrecognized argument '{arg}'")
                i += 1
                continue
            if not eq:
                if i + 1 >= len(args) or args[i + 1].startswith("--"):
                    self._invalid(f"option '{name}' requires a value")
                    i += 1
                    continue
                value = args[i + 1]
                i += 1
            if not value:
                self._invalid(f"option '{name}' requires a non-empty value")
            elif name == "--model":
                if value.upper() not in SUPPORTED_MODELS:
                    self._invalid(
                        f"unsupported model '{value}'; choose from "
                        + ", ".join(SUPPORTED_MODELS)
                    )
                else:
                    self.model_name = value.upper()
            else:
                self.input_file_path = value
            i += 1


class CommandLineInterface:
    """Coordinates argument parsing, file loading, computation and output."""

    def __init__(self, service=None):
        self.service = service or DecompositionService()
        self.model_name = None
        self.input_file_path = None

    def run(self, argv):
        parser = ArgumentParser(argv)

        if parser.show_help:
            UsageMessage().show()
            return 0
        if not parser.is_valid:
            parser.error_report.show()
            UsageMessage().show(stream=sys.stderr)
            return 2

        self.model_name = parser.model_name or DEFAULT_MODEL
        self.input_file_path = parser.input_file_path or DEFAULT_INPUT_FILE

        try:
            matrix = load_array(self.input_file_path, self.model_name)
        except FileNotFoundError as exc:
            ErrorReport("FILE_NOT_FOUND", str(exc)).show()
            return 1
        except UnicodeDecodeError as exc:
            ErrorReport(
                "FILE_READ_ERROR",
                f"cannot decode file '{self.input_file_path}' as text: {exc}",
            ).show()
            return 1
        except ValueError as exc:
            ErrorReport("INVALID_DATA", str(exc)).show()
            return 1
        except OSError as exc:
            ErrorReport(
                "FILE_READ_ERROR",
                f"cannot read file '{self.input_file_path}': {exc.strerror or exc}",
            ).show()
            return 1

        try:
            result = self.service.decompose(self.model_name, matrix)
        except (ValueError, np.linalg.LinAlgError) as exc:
            ErrorReport("COMPUTATION_ERROR", f"{self.model_name} failed: {exc}").show()
            return 1

        print(f"Algorithm: {result.algorithm_name}")
        print(f"Input file: {self.input_file_path}")
        print(f"Input shape: {matrix.shape[0]} x {matrix.shape[1]}")
        print(f"Computation time: {result.computation_time_ms} ms")
        print()
        for name, factor in zip(result.factor_names, result.factors):
            print(f"{name} ({factor.shape[0]} x {factor.shape[1]}):")
            print_array(factor)
            print()
        print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
        return 0


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(argv)
