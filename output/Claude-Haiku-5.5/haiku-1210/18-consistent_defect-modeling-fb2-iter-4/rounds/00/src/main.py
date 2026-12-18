"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  Decomposition algorithm: LU, QR, HR, GR or URV (default: LU)
    --input  Matrix data file (default: the configured default data path)
"""

import argparse
import sys

from config import DataStorageConfig
from errors import ErrorHandler
from service.decomposition_service import DecompositionService, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

DEFAULT_MODEL = "LU"


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that raises instead of exiting, so usage can be reported uniformly."""

    def error(self, message):
        raise ValueError(message)


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(self, service=None, config=None, error_handler=None):
        self.service = service if service is not None else DecompositionService()
        self.config = config if config is not None else DataStorageConfig()
        self.error_handler = error_handler if error_handler is not None else ErrorHandler()

    def _build_parser(self):
        parser = _UsageArgumentParser(prog="main.py", add_help=False)
        parser.add_argument("--model", default=None)
        parser.add_argument("--input", dest="input_path", default=None)
        parser.add_argument("-h", "--help", action="store_true")
        return parser

    def run(self, argv=None):
        """Run the CLI. Returns the process exit code."""
        parser = self._build_parser()
        try:
            args = parser.parse_args(argv)
        except ValueError as exc:
            self.error_handler.report_invalid_parameters(str(exc))
            return 2

        if args.help:
            self.error_handler.print_usage()
            return 0

        model = (args.model if args.model is not None else DEFAULT_MODEL).upper()
        if model not in SUPPORTED_MODELS:
            self.error_handler.report_invalid_parameters(
                "unsupported model '{}'; choose one of: {}".format(
                    args.model, ", ".join(SUPPORTED_MODELS)))
            return 2

        input_path = args.input_path if args.input_path else self.config.get_default_path()

        try:
            matrix = self.service.load_matrix(input_path, model)
        except FileNotFoundError:
            self.error_handler.report_file_error(
                "input file not found: '{}'".format(input_path))
            return 1
        except IsADirectoryError:
            self.error_handler.report_file_error(
                "input path is a directory, not a file: '{}'".format(input_path))
            return 1
        except PermissionError:
            self.error_handler.report_file_error(
                "permission denied reading input file: '{}'".format(input_path))
            return 1
        except OSError as exc:
            self.error_handler.report_file_error(
                "cannot read input file '{}': {}".format(input_path, exc))
            return 1
        except ValueError as exc:
            self.error_handler.report_file_error(
                "invalid matrix data in '{}': {}".format(input_path, exc))
            return 1

        try:
            result = self.service.decompose(model, matrix)
        except ValueError as exc:
            self.error_handler.report_computation_error(
                "{} decomposition failed: {}".format(model, exc))
            return 1

        print("Algorithm: {}".format(result.algorithmName))
        for label, factor in zip(result.factorNames, result.factors):
            print("{} ({}x{}):".format(label, factor.shape[0], factor.shape[1]))
            print_array(factor)
            print()
        print("Rank of input matrix: {}".format(rank_of_matrix(matrix)))
        return 0


def main(argv=None):
    cli = CommandLineInterface()
    return cli.run(argv)


if __name__ == "__main__":
    sys.exit(main())
