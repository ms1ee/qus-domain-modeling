"""Command line interface for the Matrix Decomposition Toolkit."""
import argparse
import sys

from decomposition_service import DecompositionService
from utils.auxiliary import MatrixFormatter
from utils.matrixFromFile import load_array, SUPPORTED_MODELS


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "           (if omitted, all algorithms are run)\n"
    "  --input  matrix data file (TXT, space-separated; '#' comment lines allowed)\n"
)


class _UsageError(Exception):
    """Raised when command line arguments are invalid."""


class _ArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises instead of exiting on errors."""

    def error(self, message):
        raise _UsageError(message)


class CommandLineInterface:
    """Parses command line arguments and drives the decomposition service."""

    def __init__(self, service=None, formatter=None):
        self.model = None
        self.inputFilePath = None
        self.service = service if service is not None else DecompositionService()
        self.formatter = formatter if formatter is not None else MatrixFormatter()

    def parse_arguments(self, argv):
        """Parse argv and store the model and input file path on the instance."""
        parser = _ArgumentParser(prog="main.py", add_help=True, usage=USAGE)
        parser.add_argument("--model", type=str, default=None)
        parser.add_argument("--input", dest="input_path", type=str, default=None)
        args = parser.parse_args(argv)
        self.model = args.model.strip().upper() if args.model is not None else None
        self.inputFilePath = args.input_path
        return args

    def run(self, argv=None):
        """Execute the tool. Returns an exit code (0 success, 1 runtime error, 2 usage error)."""
        if argv is None:
            argv = sys.argv[1:]

        try:
            self.parse_arguments(argv)
        except _UsageError as exc:
            print(USAGE, file=sys.stderr)
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if not self.inputFilePath:
            print(USAGE, file=sys.stderr)
            print("Error: --input FILE_PATH is required.", file=sys.stderr)
            return 2

        if self.model is not None and self.model not in SUPPORTED_MODELS:
            print(USAGE, file=sys.stderr)
            print(
                f"Error: unsupported model '{self.model}'. "
                f"Choose from: {', '.join(SUPPORTED_MODELS)}.",
                file=sys.stderr,
            )
            return 2

        models = [self.model] if self.model is not None else list(SUPPORTED_MODELS)

        # When no model is given, load generically (no square-matrix requirement);
        # algorithm-specific failures are reported per algorithm below.
        load_model = self.model if self.model is not None else "URV"
        try:
            A = load_array(self.inputFilePath, load_model)
        except FileNotFoundError:
            print(f"Error: input file not found: {self.inputFilePath}", file=sys.stderr)
            return 1
        except IsADirectoryError:
            print(f"Error: input path is a directory, not a file: {self.inputFilePath}",
                  file=sys.stderr)
            return 1
        except PermissionError:
            print(f"Error: permission denied when reading: {self.inputFilePath}",
                  file=sys.stderr)
            return 1
        except UnicodeDecodeError:
            print(f"Error: input file is not a valid text file: {self.inputFilePath}",
                  file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"Error: cannot read input file {self.inputFilePath}: {exc}", file=sys.stderr)
            return 1
        except ValueError as exc:
            print(f"Error: invalid matrix data in {self.inputFilePath}: {exc}", file=sys.stderr)
            return 1

        exit_code = 0
        for model in models:
            try:
                result = self.service.decompose(model, A)
            except ValueError as exc:
                print(f"Error [{model}]: {exc}", file=sys.stderr)
                exit_code = 1
                continue

            print(f"=== {result.algorithmName} decomposition ===")
            for key, matrix in result.factors.items():
                print(f"{key}:")
                self.formatter.print_matrix(matrix)
            print(f"Rank of input matrix: {result.rank}")
            print()

        return exit_code
