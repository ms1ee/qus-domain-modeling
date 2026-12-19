"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from service.decomposition_service import DecompositionService  # noqa: E402
from utils.auxiliary import print_array  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402
from utils.errors import ValidationError  # noqa: E402
from utils.matrixFromFile import SUPPORTED_MODELS, load_array  # noqa: E402

DEFAULT_MODEL = "LU"

USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    f"  --model ALGORITHM   decomposition algorithm: {', '.join(SUPPORTED_MODELS)} "
    f"(default: {DEFAULT_MODEL})\n"
    "  --input FILE_PATH   matrix data file (TXT; values separated by commas,\n"
    "                      semicolons or whitespace; '#' starts a comment line)\n"
    "                      (default: data/matrix.txt in the project root)\n"
    "  -h, --help          show this help message"
)


def parse_arguments(argv):
    """
    Parse command-line arguments.

    Returns (model, input_path, show_help).
    Raises ValidationError for invalid parameters.
    """
    model = None
    input_path = None
    show_help = False

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            show_help = True
        elif arg.startswith("--model="):
            model = arg.split("=", 1)[1]
        elif arg == "--model":
            if i + 1 >= len(argv):
                raise ValidationError("--model requires a value.", USAGE)
            i += 1
            model = argv[i]
        elif arg.startswith("--input="):
            input_path = arg.split("=", 1)[1]
        elif arg == "--input":
            if i + 1 >= len(argv):
                raise ValidationError("--input requires a file path.", USAGE)
            i += 1
            input_path = argv[i]
        else:
            raise ValidationError(f"Unknown argument '{arg}'.", USAGE)
        i += 1

    if model is None:
        model = DEFAULT_MODEL
    model = model.strip().upper()
    if model not in SUPPORTED_MODELS:
        raise ValidationError(
            f"Unsupported model '{model}'. Supported models: {', '.join(SUPPORTED_MODELS)}.",
            USAGE,
        )
    if input_path is not None and input_path.strip() == "":
        raise ValidationError("--input requires a non-empty file path.", USAGE)

    return model, input_path, show_help


def run(argv):
    try:
        model, input_path, show_help = parse_arguments(argv)
    except ValidationError as error:
        print(f"Error: {error.message}", file=sys.stderr)
        print(error.usage_instructions, file=sys.stderr)
        return 2

    if show_help:
        print(USAGE)
        return 0

    path = DataManager().resolve_input_path(input_path)

    try:
        matrix = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{path}'.", file=sys.stderr)
        print("Use --input FILE_PATH to specify an existing matrix file.", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{path}'.", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{path}'.", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{path}' is not a valid UTF-8 text file.", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Error: cannot read input file '{path}': {error}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Error: invalid matrix data in '{path}': {error}", file=sys.stderr)
        return 1

    service = DecompositionService()
    try:
        result = service.decompose(model, matrix)
    except ValidationError as error:
        print(f"Error: {error.message}", file=sys.stderr)
        print(error.usage_instructions, file=sys.stderr)
        return 2
    except Exception as error:  # numerical failures are reported, not raised
        print(f"Error: decomposition with {model} failed: {error}", file=sys.stderr)
        return 1

    rows, cols = matrix.shape
    print(f"Algorithm: {result.algorithm}")
    print(f"Input: {path}")
    print(f"Matrix size: {rows} x {cols}")
    for label, factor in result.factors.items():
        f_rows, f_cols = factor.shape
        print()
        print(f"{label} ({f_rows} x {f_cols}):")
        print_array(factor)
    print()
    print(f"Rank: {result.rank}")
    print(f"Status: {result.status}")
    return 0


def main():
    sys.exit(run(sys.argv[1:]))


if __name__ == "__main__":
    main()
