"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys

from decomposition_service import DecompositionService, UnsupportedAlgorithmError
from data_manager import DataManager
from utils.auxiliary import print_array


USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR, URV
  --input FILE_PATH   Matrix data file (TXT, values separated by spaces,
                      commas or semicolons; lines starting with '#' are
                      comments and blank lines are ignored).
                      Default: <default data directory>/matrix.txt

Examples:
  python main.py --model LU --input data/matrix.txt
  python main.py --model URV
"""


class UsageInstructions:
    """Holds the usage text displayed on invalid parameters."""

    def __init__(self, text=USAGE_TEXT):
        self.text = text

    def display(self, stream=None):
        stream = stream if stream is not None else sys.stderr
        stream.write(self.text)


class _ArgumentError(Exception):
    """Raised by the parser instead of exiting the process."""


class _QuietArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise _ArgumentError(message)


class CommandLineInterface:
    """Parses command-line arguments and invokes the decomposition service."""

    def __init__(self, service=None, data_manager=None, usage=None):
        self.data_manager = data_manager if data_manager is not None else DataManager()
        self.service = service if service is not None else DecompositionService(self.data_manager)
        self.usage = usage if usage is not None else UsageInstructions()

    def _build_parser(self):
        parser = _QuietArgumentParser(add_help=False, prog="main.py")
        parser.add_argument("--model", default=None)
        parser.add_argument("--input", dest="input_path", default=None)
        parser.add_argument("-h", "--help", action="store_true")
        return parser

    def _usage_error(self, message):
        print(f"Error: {message}", file=sys.stderr)
        self.usage.display(sys.stderr)
        return 1

    def run(self, argv):
        parser = self._build_parser()
        try:
            args = parser.parse_args(argv)
        except _ArgumentError as exc:
            return self._usage_error(str(exc))

        if args.help:
            print(self.usage.text, end="")
            return 0

        if args.model is None:
            return self._usage_error("--model is required.")

        model = args.model.strip().upper()
        if model not in self.service.supportedAlgorithmNames:
            return self._usage_error(
                f"unsupported algorithm '{args.model}'. Supported: "
                + ", ".join(self.service.supportedAlgorithmNames)
            )

        try:
            path = self.data_manager.resolve_path(args.input_path)
        except ValueError as exc:
            return self._usage_error(str(exc))

        try:
            matrix = self.data_manager.load_matrix(path, model)
        except FileNotFoundError:
            print(f"Error: input file not found: {path}", file=sys.stderr)
            return 1
        except IsADirectoryError:
            print(f"Error: input path is a directory, not a file: {path}", file=sys.stderr)
            return 1
        except PermissionError:
            print(f"Error: permission denied reading input file: {path}", file=sys.stderr)
            return 1
        except UnicodeDecodeError:
            print(f"Error: input file is not valid UTF-8 text: {path}", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"Error: cannot read input file '{path}': {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"Error: invalid matrix data in '{path}': {exc}", file=sys.stderr)
            return 1

        try:
            result = self.service.decompose(model, matrix)
        except UnsupportedAlgorithmError as exc:
            return self._usage_error(str(exc))
        except ValueError as exc:
            print(f"Error: cannot apply {model} decomposition: {exc}", file=sys.stderr)
            return 1

        self._print_result(model, path, matrix, result)
        return 0

    def _print_result(self, model, path, matrix, result):
        print(f"Algorithm: {result.algorithmName}")
        print(f"Input: {path}")
        print(f"Matrix A ({matrix.shape[0]} x {matrix.shape[1]}):")
        print_array(matrix)
        for name, factor in zip(result.factorNames, result.factors):
            print(f"{name} ({factor.shape[0]} x {factor.shape[1]}):")
            print_array(factor)
        print(f"Rank: {result.rank}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(list(argv))
