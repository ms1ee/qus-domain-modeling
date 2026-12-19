"""Entry point: python main.py [--model ALGORITHM] [--input FILE_PATH]"""

import sys

from cli import CommandLineParser, UsageError
from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.storage import DataStorageManager


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    parser = CommandLineParser()
    try:
        args = parser.parse(argv)
    except UsageError as exc:
        if str(exc) == "__help__":
            print(parser.usageText)
            return 0
        print(f"Error: {exc}", file=sys.stderr)
        print(parser.usageText, file=sys.stderr)
        return 2

    input_path = args.inputPath
    if input_path is None:
        input_path = DataStorageManager().default_input_path()

    service = DecompositionService()
    try:
        A, result = service.decompose_file(args.model, input_path)
    except FileNotFoundError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except IsADirectoryError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except PermissionError as exc:
        print(f"File error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"File error: could not read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {result.algorithmName}")
    print(f"Input matrix ({A.shape[0]}x{A.shape[1]}):")
    print_array(A)
    for label, matrix in result.factors:
        print(f"{label} ({matrix.shape[0]}x{matrix.shape[1]}):")
        print_array(matrix)
    print(f"Rank: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
