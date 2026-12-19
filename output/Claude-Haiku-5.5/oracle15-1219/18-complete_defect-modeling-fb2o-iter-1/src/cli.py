import sys
from dataclasses import dataclass
from typing import List, Optional

from decomposition_service import DecompositionService
from utils.matrixFromFile import SUPPORTED_MODELS, load_array, resolve_file_path
from utils.auxiliary import print_array, rank_of_matrix


USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR or URV\n"
    "  --input FILE_PATH   path to a TXT matrix data file\n"
    "                      ('#' starts a comment; blank lines are ignored)\n"
    "Options:\n"
    "  -h, --help          show this usage message and exit"
)


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class ErrorHandler:
    """Reports usage problems and runtime errors to the user."""

    def __init__(self, usage_message: str = USAGE_TEXT):
        self.usage_message = usage_message

    def report_usage(self, reason: Optional[str] = None) -> int:
        if reason:
            print(f"Error: {reason}", file=sys.stderr)
        print(self.usage_message, file=sys.stderr)
        return 2

    def report_error(self, message: str) -> int:
        print(f"Error: {message}", file=sys.stderr)
        return 1


@dataclass
class CommandLineArguments:
    model: Optional[str] = None
    input_file_path: Optional[str] = None
    help_requested: bool = False


class CommandLineInterface:
    def __init__(self, raw_arguments: List[str]):
        self.raw_arguments = list(raw_arguments)
        self.error_handler = ErrorHandler()

    def parse(self) -> CommandLineArguments:
        result = CommandLineArguments()
        args = self.raw_arguments
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in ("-h", "--help"):
                result.help_requested = True
                i += 1
            elif arg.startswith("--model="):
                result.model = arg.split("=", 1)[1]
                i += 1
            elif arg.startswith("--input="):
                result.input_file_path = arg.split("=", 1)[1]
                i += 1
            elif arg in ("--model", "--input"):
                if i + 1 >= len(args) or args[i + 1].startswith("--"):
                    raise UsageError(f"missing value for {arg}")
                value = args[i + 1]
                if arg == "--model":
                    result.model = value
                else:
                    result.input_file_path = value
                i += 2
            else:
                raise UsageError(f"unrecognized argument: {arg}")
        return result

    def run(self) -> int:
        try:
            arguments = self.parse()
        except UsageError as exc:
            return self.error_handler.report_usage(str(exc))

        if arguments.help_requested:
            print(self.error_handler.usage_message)
            return 0

        if arguments.model is None:
            return self.error_handler.report_usage("--model is required")
        model = arguments.model.strip().upper()
        if model not in SUPPORTED_MODELS:
            return self.error_handler.report_usage(
                f"invalid model '{arguments.model}'; choose one of "
                + ", ".join(SUPPORTED_MODELS)
            )

        if not arguments.input_file_path:
            return self.error_handler.report_usage("--input is required")

        path = resolve_file_path(arguments.input_file_path)
        try:
            matrix = load_array(path, model)
        except OSError as exc:
            return self.error_handler.report_error(
                f"cannot read matrix file '{arguments.input_file_path}': {exc}"
            )
        except ValueError as exc:
            return self.error_handler.report_error(
                f"invalid matrix data in '{arguments.input_file_path}': {exc}"
            )

        service = DecompositionService()
        try:
            result = service.run(model, matrix)
        except (ValueError, ArithmeticError) as exc:
            return self.error_handler.report_error(
                f"{model} decomposition failed: {exc}"
            )

        print(f"Algorithm: {result.algorithm_name}")
        print(f"Computation time: {result.computation_time_ms:.3f} ms")
        print(f"Input matrix shape: {matrix.shape[0]} x {matrix.shape[1]}")
        for label, factor in result.factors:
            print(f"{label}:")
            print_array(factor)
        print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
        return 0


def main(argv: List[str]) -> int:
    return CommandLineInterface(argv).run()
