"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys

from config import DefaultPathConfig
from service import MatrixDecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import SUPPORTED_MODELS, load_array

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that reports usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"usage: {USAGE}\n")
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write("Run 'python main.py -h' for more information.\n")
        sys.exit(2)


def _model_type(value):
    return str(value).upper()


class CommandLineInterface:
    """Parses command-line arguments and runs the requested decompositions."""

    def __init__(self, service=None, pathConfig=None):
        self.model = None
        self.inputFilePath = None
        self.service = service or MatrixDecompositionService()
        self.pathConfig = pathConfig or DefaultPathConfig()

    def build_parser(self):
        parser = _UsageArgumentParser(
            prog="main.py",
            description="Matrix decomposition toolkit.",
            usage=USAGE,
        )
        parser.add_argument(
            "--model",
            type=_model_type,
            choices=SUPPORTED_MODELS,
            default=None,
            help="decomposition algorithm: LU, QR, HR, GR or URV (default: run all)",
        )
        parser.add_argument(
            "--input",
            dest="input",
            default=None,
            help="path to matrix data file (default: data/matrix.txt)",
        )
        return parser

    def parse(self, argv=None):
        args = self.build_parser().parse_args(argv)
        self.model = args.model
        self.inputFilePath = args.input or self.pathConfig.get_default_path()
        return self

    def run(self, argv=None):
        """Run the CLI and return a process exit code."""
        self.parse(argv)

        try:
            A = load_array(self.inputFilePath, self.model or "QR")
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        codes = [self.model] if self.model else self.service.available_codes()
        exit_code = 0
        for code in codes:
            try:
                result = self.service.decompose(code, A)
            except (ValueError, ArithmeticError) as exc:
                print(f"Error [{code}]: {exc}", file=sys.stderr)
                exit_code = 1
                continue

            algorithm = self.service.get_algorithm(code)
            print(f"== {algorithm.name} ({algorithm.code}) ==")
            for label, factor in zip(result.labels, result.factors):
                print(f"{label} =")
                print_array(factor)
            print(f"Rank: {result.rank}")
            print()
        return exit_code


def main(argv=None):
    return CommandLineInterface().run(argv)
