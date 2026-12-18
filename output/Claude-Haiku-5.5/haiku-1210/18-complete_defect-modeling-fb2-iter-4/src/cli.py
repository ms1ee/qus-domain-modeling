"""Command-line interface for the Matrix Decomposition Toolkit."""
import sys
from typing import List, Optional

from model.registry import ALGORITHMS
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import load_array, resolve_input_path


USAGE_TEXT = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR or URV
                      (omit to run all algorithms)
  --input FILE_PATH   matrix data file (TXT). Relative paths that do not
                      exist are also looked up in the default data directory
  -h, --help          show this message"""


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class CommandLineInterface:
    """Parses command-line arguments and runs the selected decompositions."""

    def __init__(self, argv: Optional[List[str]] = None):
        self.modelArgument: Optional[str] = None
        self.inputFilePath: Optional[str] = None
        self.usageText: str = USAGE_TEXT
        self.showHelp: bool = False
        self.parse_error: Optional[str] = None
        args = list(sys.argv[1:] if argv is None else argv)
        try:
            self._parse(args)
        except UsageError as exc:
            self.parse_error = str(exc)

    def _parse(self, args: List[str]) -> None:
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in ("-h", "--help"):
                self.showHelp = True
                i += 1
                continue
            if not arg.startswith("--"):
                raise UsageError(f"unrecognized argument '{arg}'")
            if "=" in arg:
                name, value = arg.split("=", 1)
            else:
                name, value = arg, None
            if name not in ("--model", "--input"):
                raise UsageError(f"unrecognized option '{name}'")
            if value is None:
                if i + 1 >= len(args):
                    raise UsageError(f"option {name} requires a value")
                value = args[i + 1]
                i += 1
            if name == "--model":
                if self.modelArgument is not None:
                    raise UsageError("option --model given more than once")
                normalized = value.strip().upper()
                if normalized not in ALGORITHMS:
                    raise UsageError(
                        f"invalid algorithm '{value}'; choose from "
                        f"{', '.join(ALGORITHMS.keys())}"
                    )
                self.modelArgument = normalized
            else:
                if self.inputFilePath is not None:
                    raise UsageError("option --input given more than once")
                if not value.strip():
                    raise UsageError("option --input requires a non-empty path")
                self.inputFilePath = value
            i += 1

    def run(self) -> int:
        if self.showHelp:
            print(self.usageText)
            return 0
        if self.parse_error is not None:
            print(f"Error: {self.parse_error}", file=sys.stderr)
            print(self.usageText, file=sys.stderr)
            return 2
        if self.inputFilePath is None:
            print("Error: missing required option --input", file=sys.stderr)
            print(self.usageText, file=sys.stderr)
            return 2

        path = resolve_input_path(self.inputFilePath)
        models = [self.modelArgument] if self.modelArgument else list(ALGORITHMS.keys())

        status = 0
        for name in models:
            try:
                self._process(name, path)
            except OSError as exc:
                print(f"Error: cannot read input file '{path}': {exc}", file=sys.stderr)
                return 1
            except ValueError as exc:
                print(f"Error [{name}]: {exc}", file=sys.stderr)
                status = 1
        return status

    def _process(self, name: str, path: str) -> None:
        algorithm = ALGORITHMS[name]
        A = load_array(path, name)
        rows, cols = A.shape

        print(f"=== {algorithm.name}: {algorithm.description} ===")
        print(f"Input matrix ({rows} x {cols}):")
        print_array(A)
        print(f"Rank: {rank_of_matrix(A)}")

        factors = algorithm.run(A)
        for (label, role), factor in zip(algorithm.factors, factors):
            print(f"{label} ({role}), shape {factor.shape[0]} x {factor.shape[1]}:")
            print_array(factor)
        print()


def main(argv: Optional[List[str]] = None) -> int:
    cli = CommandLineInterface(argv)
    return cli.run()
