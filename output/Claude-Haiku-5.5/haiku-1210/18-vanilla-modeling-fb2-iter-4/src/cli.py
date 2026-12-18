"""Command-line interface for the Matrix Decomposition Toolkit."""

import sys

import numpy as np

from service import DecompositionService, DecompositionResult
from utils.matrixFromFile import load_array, MatrixFileError
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_storage import DataStorageManager

DEFAULT_MODEL = "LU"

USAGE = """Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]

Options:
  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV
                      (default: LU)
  --input FILE_PATH   Matrix data file (TXT, space-separated values,
                      '#' comment lines and blank lines allowed)
                      (default: <project>/data/matrix.txt)
  -h, --help          Show this usage message and exit
"""


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class CommandLineParser:
    """Parses --model and --input command-line arguments."""

    def __init__(self, supportedModels):
        self.supportedModels = [m.upper() for m in supportedModels]
        self.modelName = DEFAULT_MODEL
        self.inputPath = None
        self.showHelp = False

    def parse(self, argv):
        i = 0
        while i < len(argv):
            arg = argv[i]
            if arg in ("-h", "--help"):
                self.showHelp = True
                i += 1
                continue

            if arg.startswith("--"):
                opt, eq, value = arg.partition("=")
                if opt not in ("--model", "--input"):
                    raise UsageError(f"unknown option '{opt}'")
                if not eq:
                    if i + 1 >= len(argv):
                        raise UsageError(f"option '{opt}' requires a value")
                    value = argv[i + 1]
                    i += 1
                if not value:
                    raise UsageError(f"option '{opt}' requires a non-empty value")

                if opt == "--model":
                    model = value.upper()
                    if model not in self.supportedModels:
                        raise UsageError(
                            f"invalid model '{value}'; expected one of "
                            f"{', '.join(self.supportedModels)}"
                        )
                    self.modelName = model
                else:
                    self.inputPath = value
            else:
                raise UsageError(f"unexpected argument '{arg}'")
            i += 1
        return self


def print_result(result: DecompositionResult, A, modelName: str) -> None:
    print(f"Algorithm: {result.algorithmName} ({modelName})")
    for name, factor in zip(result.factorNames, result.factors):
        rows, cols = factor.shape
        print(f"{name} ({rows}x{cols}):")
        print_array(factor)
        print()
    print(f"Rank of input matrix: {rank_of_matrix(A)}")


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    service = DecompositionService()
    parser = CommandLineParser(service.supported_models())

    try:
        parser.parse(argv)
    except UsageError as exc:
        print(f"Error: {exc.message}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if parser.showHelp:
        print(USAGE)
        return 0

    storage = DataStorageManager()
    path = storage.resolve_input_path(parser.inputPath)

    try:
        A = load_array(path, parser.modelName)
    except MatrixFileError as exc:
        print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1

    try:
        result = service.decompose(parser.modelName, A)
    except (ValueError, np.linalg.LinAlgError) as exc:
        print(f"Error [decomposition_failed]: {exc}", file=sys.stderr)
        return 1

    print_result(result, A, parser.modelName)
    return 0
