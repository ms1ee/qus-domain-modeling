"""Command-line entry point for the matrix decomposition toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import sys

import numpy as np

from config import DEFAULT_DATA_PATH, SUPPORTED_MODELS
from service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.matrixFromFile import MatrixFileError, load_array

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model  decomposition algorithm: {' | '.join(SUPPORTED_MODELS)} "
    "(default: run all)\n"
    f"  --input  path to matrix TXT file (default: {DEFAULT_DATA_PATH})\n"
    "  -h, --help  show this help message"
)


class UsageError(Exception):
    """Raised for invalid command-line arguments."""


def parse_arguments(argv):
    """Parse command-line arguments.

    Returns:
        (model, input_path, show_help)
    """
    model = None
    input_path = None
    show_help = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            show_help = True
            i += 1
            continue

        if "=" in arg and arg.startswith("--"):
            name, value = arg.split("=", 1)
            i += 1
        elif arg in ("--model", "--input"):
            name = arg
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                raise UsageError(f"option {name} requires a value")
            value = argv[i + 1]
            i += 2
        else:
            raise UsageError(f"unrecognized argument '{arg}'")

        if name == "--model":
            if model is not None:
                raise UsageError("--model given more than once")
            if not value.strip():
                raise UsageError("--model value must not be empty")
            if value.strip().upper() not in SUPPORTED_MODELS:
                raise UsageError(
                    f"unsupported model '{value}'. Choose from: "
                    f"{', '.join(SUPPORTED_MODELS)}"
                )
            model = value.strip().upper()
        elif name == "--input":
            if input_path is not None:
                raise UsageError("--input given more than once")
            if not value.strip():
                raise UsageError("--input value must not be empty")
            input_path = value
        else:
            raise UsageError(f"unrecognized option '{name}'")

    return model, input_path, show_help


def _print_result(service, code, result, A):
    algorithm = service.get_algorithm(code)
    print(f"=== {algorithm.name} ({code}) ===")
    for label, factor in zip(algorithm.factor_names, result.factors):
        print(f"{label}:")
        print_array(factor)
    print(f"Verification error: {result.verificationError:.6e}")
    print(f"Valid: {'yes' if result.isValid else 'no'}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)

    try:
        model, input_path, show_help = parse_arguments(argv)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    if show_help:
        print(USAGE)
        return 0

    path = input_path if input_path is not None else DEFAULT_DATA_PATH
    service = DecompositionService()
    codes = [model] if model is not None else service.available_codes()

    # Fatal file-level problems (missing file, bad content) stop the run.
    load_model = model if model is not None else "URV"
    try:
        A = load_array(path, load_model)
    except MatrixFileError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Input file: {path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix:")
    print_array(A)
    print(f"Rank: {rank_of_matrix(A)}")

    status = 0
    for code in codes:
        print()
        try:
            A_code = A if code == load_model else load_array(path, code)
            result = service.run(code, A_code)
        except MatrixFileError as exc:
            print(f"[{code}] skipped: {exc}")
            status = 1
            continue
        except (ValueError, np.linalg.LinAlgError) as exc:
            print(f"[{code}] failed: {exc}")
            status = 1
            continue
        _print_result(service, code, result, A_code)

    return status


if __name__ == "__main__":
    sys.exit(main())
