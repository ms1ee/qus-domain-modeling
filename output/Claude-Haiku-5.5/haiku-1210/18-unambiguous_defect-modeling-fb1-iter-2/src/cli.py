import argparse
import sys

from service import DecompositionService, VERSION_TAG
from utils.data_manager import DataManager
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import VALID_MODELS

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm, one of: " + ", ".join(VALID_MODELS) + "\n"
    "  --input  path to a TXT matrix file (values separated by spaces, commas or semicolons;\n"
    "           lines starting with '#' and blank lines are ignored)\n"
    "  If --input is omitted, the default data file in the default storage path is used."
)


class UsageError(Exception):
    """Raised for invalid command-line parameters."""


class ErrorMessage:
    def __init__(self, text, isUsageInstruction=False):
        self.text = text
        self.isUsageInstruction = isUsageInstruction

    def show(self):
        stream = sys.stderr
        print(self.text, file=stream)
        if self.isUsageInstruction:
            print(USAGE_TEXT, file=stream)


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


class CommandLineInterface:
    def __init__(self, argv=None):
        self.argv = list(argv) if argv is not None else []
        self.modelArgument = None
        self.inputArgument = None
        self.service = DecompositionService()
        self.dataManager = DataManager()

    def _build_parser(self):
        parser = _ArgumentParser(prog="main.py", add_help=False)
        parser.add_argument("--model", type=str.upper, choices=VALID_MODELS, default=None)
        parser.add_argument("--input", type=str, default=None)
        parser.add_argument("-h", "--help", action="store_true")
        return parser

    def parse(self):
        parser = self._build_parser()
        args = parser.parse_args(self.argv)
        self.modelArgument = args.model
        self.inputArgument = args.input
        return args

    def run(self):
        try:
            args = self.parse()
        except UsageError as exc:
            ErrorMessage("Error: invalid parameters: " + str(exc), True).show()
            return 2

        if args.help:
            print(USAGE_TEXT)
            return 0

        if self.modelArgument is None:
            ErrorMessage("Error: --model is required.", True).show()
            return 2

        if self.inputArgument is not None:
            input_path = self.inputArgument
        else:
            input_path = self.dataManager.default_file_path()

        try:
            A = self.dataManager.load_matrix(input_path, self.modelArgument)
        except FileNotFoundError:
            ErrorMessage(f"Error: input file not found: {input_path}").show()
            return 1
        except PermissionError:
            ErrorMessage(f"Error: permission denied when reading file: {input_path}").show()
            return 1
        except IsADirectoryError:
            ErrorMessage(f"Error: input path is a directory, not a file: {input_path}").show()
            return 1
        except UnicodeDecodeError:
            ErrorMessage(f"Error: input file is not a valid text file: {input_path}").show()
            return 1
        except OSError as exc:
            ErrorMessage(f"Error: cannot read input file {input_path}: {exc}").show()
            return 1
        except ValueError as exc:
            ErrorMessage(f"Error: invalid matrix data in {input_path}: {exc}").show()
            return 1

        try:
            result = self.service.decompose(self.modelArgument, A)
        except Exception as exc:  # pragma: no cover - defensive
            ErrorMessage(f"Error: decomposition failed: {exc}").show()
            return 1

        self._print_result(A, result)
        return 0

    def _print_result(self, A, result):
        algorithm = self.service.get_algorithm(result.algorithmCode)
        print(f"Algorithm: {algorithm.code} ({algorithm.fullName})")
        print(f"Matrix rank: {result.rank}")
        print("Input matrix A:")
        print_array(A)
        for name, matrix in result.factors:
            print(f"{name}:")
            print_array(matrix)
        status = "PASSED" if result.verified else "FAILED"
        print(f"Verification ({status}), reconstruction error: {result.reconstruction_error:.3e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    cli = CommandLineInterface(argv)
    return cli.run()
