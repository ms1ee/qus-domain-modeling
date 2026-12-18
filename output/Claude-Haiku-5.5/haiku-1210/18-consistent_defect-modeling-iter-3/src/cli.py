"""Command-line interface for the matrix decomposition toolkit."""

import argparse
import sys

import numpy as np

from decomposition_service import DecompositionService, DecompositionResult
from errors import FileError, ValidationError, USAGE_INSTRUCTIONS
from utils.auxiliary import MatrixFormatter


class _ArgumentParser(argparse.ArgumentParser):
    """Argument parser that reports errors as ValidationError instead of exiting."""

    def error(self, message):
        raise ValidationError(message, USAGE_INSTRUCTIONS)


def _build_parser():
    parser = _ArgumentParser(
        prog="main.py",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
        add_help=True,
    )
    parser.add_argument("--model", default=None, metavar="ALGORITHM",
                        help="decomposition algorithm: LU, QR, HR, GR or URV")
    parser.add_argument("--input", default=None, metavar="FILE_PATH",
                        help="path to the matrix data file (whitespace-separated)")
    return parser


class CommandLineInterface:
    """Parses arguments, invokes the decomposition service and prints results."""

    def __init__(self, service=None, formatter=None):
        self.service = service or DecompositionService()
        self.formatter = formatter or MatrixFormatter()
        self.parser = _build_parser()

    def run(self, argv=None) -> int:
        try:
            args = self.parser.parse_args(argv)
            code = self._resolve_model(args.model)
            if not args.input:
                raise ValidationError("missing required argument --input", USAGE_INSTRUCTIONS)
            result = self.service.load_and_decompose(code, args.input)
            self._print_result(result)
            return 0
        except ValidationError as exc:
            print(f"Error: {exc.message}", file=sys.stderr)
            print(exc.usage_instructions, file=sys.stderr)
            return 2
        except FileError as exc:
            print(f"File error: {exc}", file=sys.stderr)
            return 1
        except (ValueError, np.linalg.LinAlgError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    def _resolve_model(self, model):
        if model is None:
            raise ValidationError("missing required argument --model", USAGE_INSTRUCTIONS)
        algorithm = self.service.get_algorithm(model)
        return algorithm.code

    def _print_result(self, result: DecompositionResult):
        algorithm = self.service.get_algorithm(result.algorithm_code)
        print(f"Algorithm: {algorithm.name} ({algorithm.code})")
        for name, matrix in result.factors.items():
            print(f"{name} ({matrix.shape[0]}x{matrix.shape[1]}):")
            print(self.formatter.format(matrix))
        print(f"Rank: {result.rank}")
