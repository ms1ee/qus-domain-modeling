"""Command-line interface, usage helper and error reporter."""

import sys

from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import load_array, VALID_MODELS
from utils.storage import StorageConfig


EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


class UsageError(ValueError):
    """Raised when command-line arguments are invalid."""


class UsageHelper:
    """Provides usage instructions for the command-line tool."""

    usageText = (
        "Usage:\n"
        "  python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        "\n"
        "Options:\n"
        "  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR, URV\n"
        "                      (optional; runs all algorithms when omitted)\n"
        "  --input FILE_PATH   Path to a TXT matrix file (optional; defaults to\n"
        "                      the default data path)\n"
        "  -h, --help          Show this help message\n"
        "\n"
        "Matrix files: values separated by spaces, tabs, commas or semicolons.\n"
        "Lines starting with '#' and blank lines are ignored.\n"
    )

    def show(self, stream=None):
        if stream is None:
            stream = sys.stdout
        stream.write(self.usageText)


class ErrorReporter:
    """Reports error messages to standard error."""

    def __init__(self, errorMessage=""):
        self.errorMessage = errorMessage

    def report(self):
        sys.stderr.write(f"Error: {self.errorMessage}\n")


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(self):
        self.modelName = None
        self.inputPath = None
        self.service = DecompositionService()
        self.storage = StorageConfig()
        self.usage = UsageHelper()

    def parse(self, argv):
        """Parse argv. Returns True if help was requested."""
        self.modelName = None
        self.inputPath = None
        help_requested = False
        i = 0
        while i < len(argv):
            arg = argv[i]
            if arg in ("-h", "--help"):
                help_requested = True
                i += 1
                continue
            name, value = None, None
            if arg.startswith("--model") or arg.startswith("--input"):
                if "=" in arg:
                    name, value = arg.split("=", 1)
                else:
                    name = arg
                    if i + 1 >= len(argv):
                        raise UsageError(f"option '{name}' requires a value")
                    value = argv[i + 1]
                    i += 1
                if name == "--model":
                    if self.modelName is not None:
                        raise UsageError("option '--model' given more than once")
                    upper = value.strip().upper()
                    if upper not in VALID_MODELS:
                        raise UsageError(
                            f"invalid model '{value}'; choose from {', '.join(VALID_MODELS)}"
                        )
                    self.modelName = upper
                elif name == "--input":
                    if self.inputPath is not None:
                        raise UsageError("option '--input' given more than once")
                    if not value.strip():
                        raise UsageError("input file path must not be empty")
                    self.inputPath = value
                else:
                    raise UsageError(f"unrecognized option '{arg}'")
                i += 1
                continue
            raise UsageError(f"unrecognized argument '{arg}'")
        return help_requested

    def run(self, argv):
        try:
            help_requested = self.parse(argv)
        except UsageError as exc:
            ErrorReporter(str(exc)).report()
            self.usage.show(sys.stderr)
            return EXIT_USAGE

        if help_requested:
            self.usage.show(sys.stdout)
            return EXIT_OK

        path = self.storage.resolve(self.inputPath)
        models = [self.modelName] if self.modelName else self.service.names()

        status = EXIT_OK
        for model in models:
            try:
                A = load_array(path, model)
            except FileNotFoundError:
                ErrorReporter(f"input file not found: '{path}'").report()
                return EXIT_ERROR
            except IsADirectoryError:
                ErrorReporter(f"input path is a directory, not a file: '{path}'").report()
                return EXIT_ERROR
            except PermissionError:
                ErrorReporter(f"permission denied reading file: '{path}'").report()
                return EXIT_ERROR
            except OSError as exc:
                ErrorReporter(f"cannot read file '{path}': {exc}").report()
                return EXIT_ERROR
            except ValueError as exc:
                ErrorReporter(f"invalid matrix data in '{path}': {exc}").report()
                return EXIT_ERROR

            try:
                result = self.service.run(model, A)
            except Exception as exc:  # computation failure for this algorithm
                ErrorReporter(f"{model} decomposition failed: {exc}").report()
                status = EXIT_ERROR
                continue

            self._print_result(result, A)
        return status

    def _print_result(self, result, A):
        print(f"== {result.algorithmName} decomposition ==")
        print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
        print_array(A)
        for label, matrix in result.factors:
            print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
            print_array(matrix)
        print(f"Rank: {result.rank}")
        print()
