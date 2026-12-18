"""Command-line interface for the Matrix Decomposition Toolkit."""
import sys
from dataclasses import dataclass
from typing import List, Optional

from model.decomposition_service import DecompositionService
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_config import DataConfig


USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV.
                      If omitted, all supported algorithms are run.
  --input FILE_PATH   Path to a matrix TXT file. If omitted, the default
                      data path is used.
  -h, --help          Show this usage text.

Matrix file format: rows of whitespace- or comma-separated numbers.
Lines starting with '#' are comments; blank lines are ignored.
"""


class UsageError(ValueError):
    """Raised when command-line arguments are invalid."""


@dataclass
class CommandLineArguments:
    model: Optional[str] = None
    inputPath: Optional[str] = None
    showHelp: bool = False


class ErrorReporter:
    def __init__(self, errorMessage: str = ""):
        self.errorMessage = errorMessage

    def report(self, message: str) -> None:
        self.errorMessage = message
        print(f"Error: {message}", file=sys.stderr)


class CommandLineInterface:
    def __init__(self):
        self.usageText = USAGE_TEXT
        self.errorReporter = ErrorReporter()
        self.service = DecompositionService()

    def parse(self, argv: List[str]) -> CommandLineArguments:
        args = CommandLineArguments()
        i = 0
        while i < len(argv):
            token = argv[i]
            if token in ("-h", "--help"):
                args.showHelp = True
                i += 1
                continue
            name = token.split("=", 1)[0]
            if name not in ("--model", "--input"):
                raise UsageError(f"unrecognized argument: {token}")
            if "=" in token:
                value = token.split("=", 1)[1]
            else:
                if i + 1 >= len(argv):
                    raise UsageError(f"option {name} requires a value")
                value = argv[i + 1]
                i += 1
            if not value:
                raise UsageError(f"option {name} requires a non-empty value")
            if name == "--model":
                model = value.upper()
                if model not in self.service.supportedModels:
                    raise UsageError(
                        f"invalid model '{value}'; choose from "
                        f"{', '.join(self.service.supportedModels)}"
                    )
                args.model = model
            else:
                args.inputPath = value
            i += 1
        return args

    def run(self, argv: List[str]) -> int:
        try:
            args = self.parse(argv)
        except UsageError as exc:
            self.errorReporter.report(str(exc))
            print(self.usageText)
            return 2

        if args.showHelp:
            print(self.usageText)
            return 0

        inputPath = args.inputPath or DataConfig().get_default_path()
        models = [args.model] if args.model else list(self.service.supportedModels)

        exitCode = 0
        try:
            for model in models:
                A = load_array(inputPath, model)
                result = self.service.decompose(model, A)
                print(f"=== {result.algorithmName} decomposition ===")
                print("Input matrix A:")
                print_array(A)
                print(f"Rank of A: {rank_of_matrix(A)}")
                for label, factor in zip(result.factorNames, result.factors):
                    print(f"{label}:")
                    print_array(factor)
                if result.isVerified:
                    print("Verification: passed")
                else:
                    print("Verification: FAILED")
                    exitCode = 1
                print()
        except FileNotFoundError:
            self.errorReporter.report(f"input file not found: {inputPath}")
            return 1
        except IsADirectoryError:
            self.errorReporter.report(f"input path is a directory, not a file: {inputPath}")
            return 1
        except PermissionError:
            self.errorReporter.report(f"permission denied when reading: {inputPath}")
            return 1
        except OSError as exc:
            self.errorReporter.report(f"cannot read input file '{inputPath}': {exc}")
            return 1
        except ValueError as exc:
            self.errorReporter.report(str(exc))
            return 1
        return exitCode
