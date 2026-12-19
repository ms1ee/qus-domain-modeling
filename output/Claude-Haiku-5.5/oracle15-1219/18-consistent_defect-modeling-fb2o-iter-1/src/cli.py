"""Command-line interface for the Matrix Decomposition Toolkit."""
import sys

from decomposition_service import DecompositionService
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, print_array_full, rank_of_matrix


USAGE_MESSAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  Decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  Path to a matrix data file (space- or comma-separated values;\n"
    "           lines starting with '#' and blank lines are ignored)\n"
    "Example: python main.py --model QR --input data/matrix.txt"
)


class ErrorHandler:
    """Reports errors and usage instructions to the user."""

    def __init__(self, usage_message=USAGE_MESSAGE):
        self.usageMessage = usage_message

    def report_usage(self, reason=None):
        if reason:
            print(f"Error: {reason}", file=sys.stderr)
        print(self.usageMessage, file=sys.stderr)

    def report_error(self, message):
        print(f"Error: {message}", file=sys.stderr)


class CommandLineInterface:
    """Parses arguments, invokes the decomposition service and prints results."""

    def __init__(self, argv=None):
        self.argv = list(argv) if argv is not None else []
        self.modelArgument = None
        self.inputFilePath = None
        self.service = DecompositionService()
        self.errors = ErrorHandler()

    def parse_arguments(self):
        """Parse argv. Returns None on success, or an error string."""
        args = self.argv
        i = 0
        while i < len(args):
            token = args[i]
            if token in ("-h", "--help"):
                return "help"
            if token.startswith("--model="):
                self.modelArgument = token.split("=", 1)[1]
            elif token.startswith("--input="):
                self.inputFilePath = token.split("=", 1)[1]
            elif token == "--model":
                if i + 1 >= len(args):
                    return "--model requires a value"
                self.modelArgument = args[i + 1]
                i += 1
            elif token == "--input":
                if i + 1 >= len(args):
                    return "--input requires a value"
                self.inputFilePath = args[i + 1]
                i += 1
            else:
                return f"unrecognized argument '{token}'"
            i += 1
        return None

    def run(self):
        problem = self.parse_arguments()
        if problem == "help":
            print(self.errors.usageMessage)
            return 0
        if problem is not None:
            self.errors.report_usage(problem)
            return 2

        if self.modelArgument is None or self.inputFilePath is None:
            self.errors.report_usage("both --model and --input are required")
            return 2

        model = self.modelArgument.upper()
        if model not in self.service.registeredAlgorithmNames:
            self.errors.report_usage(
                f"unknown algorithm '{self.modelArgument}'; choose from "
                f"{', '.join(self.service.registeredAlgorithmNames)}"
            )
            return 2

        try:
            A = load_array(self.inputFilePath, model)
        except FileNotFoundError:
            self.errors.report_error(f"input file not found: '{self.inputFilePath}'")
            return 1
        except IsADirectoryError:
            self.errors.report_error(f"input path is a directory: '{self.inputFilePath}'")
            return 1
        except PermissionError:
            self.errors.report_error(f"permission denied reading '{self.inputFilePath}'")
            return 1
        except UnicodeDecodeError:
            self.errors.report_error(f"input file is not a valid text file: '{self.inputFilePath}'")
            return 1
        except OSError as exc:
            self.errors.report_error(f"cannot read '{self.inputFilePath}': {exc}")
            return 1
        except ValueError as exc:
            self.errors.report_error(f"invalid matrix data in '{self.inputFilePath}': {exc}")
            return 1

        try:
            result = self.service.decompose(model, A)
        except ValueError as exc:
            self.errors.report_error(f"{model} decomposition failed: {exc}")
            return 1

        self._print_result(result, A)
        return 0

    @staticmethod
    def _print_result(result, A):
        print(f"Algorithm: {result.algorithmName}")
        print(f"Input matrix shape: {A.shape[0]} x {A.shape[1]}")
        print("Input matrix (full precision):")
        print_array_full(A)
        print(f"Rank: {rank_of_matrix(A)}")
        for name in result.factorNames:
            print(f"{name}:")
            print_array(result.factors[name])


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    cli = CommandLineInterface(argv)
    return cli.run()
