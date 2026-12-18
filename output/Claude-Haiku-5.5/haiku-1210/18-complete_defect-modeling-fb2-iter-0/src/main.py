"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.data_manager import DataManager  # noqa: E402


# Registry of algorithms: code -> (display name, function, factor labels).
# Adding a new algorithm only requires a new entry here.
ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization, ("P", "L", "U")),
    "QR": ("QR decomposition based on Gram-Schmidt", gram_schmidt, ("Q", "R")),
    "HR": ("Orthogonal reduction based on Householder Reduction", householder_reflection, ("Q", "R")),
    "GR": ("Orthogonal reduction based on Givens Reduction", givens_rotation, ("Q", "R")),
    "URV": ("URV decomposition", URV_factorization, ("U", "R", "V")),
}


def usage_text():
    algorithms = ", ".join(ALGORITHMS.keys())
    return (
        "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
        "\n"
        "Options:\n"
        f"  --model ALGORITHM   Decomposition algorithm ({algorithms})\n"
        "  --input FILE_PATH   Path to a TXT file containing the matrix\n"
        "                      (lines starting with '#' and blank lines are ignored)\n"
        "  -h, --help          Show this help message and exit\n"
        "\n"
        "Example:\n"
        "  python main.py --model LU --input matrix.txt\n"
    )


def usage_error(detail):
    """Print a usage message together with an error detail and return exit code 2."""
    print(f"Error: {detail}", file=sys.stderr)
    print(usage_text(), file=sys.stderr)
    return 2


def parse_arguments(argv):
    """Parse command-line arguments.

    Returns (model, input_path, error_detail, show_help).
    """
    model = None
    input_path = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            return None, None, None, True
        if arg in ("--model", "--input"):
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                return None, None, f"option {arg} requires a value", False
            value = argv[i + 1]
            if arg == "--model":
                model = value
            else:
                input_path = value
            i += 2
            continue
        if arg.startswith("--model="):
            model = arg.split("=", 1)[1]
            i += 1
            continue
        if arg.startswith("--input="):
            input_path = arg.split("=", 1)[1]
            i += 1
            continue
        return None, None, f"unrecognized argument '{arg}'", False
    return model, input_path, None, False


def print_result(code, name, factors, labels, source_path, A):
    print(f"Algorithm: {code} ({name})")
    print(f"Input: {source_path} (rows={A.shape[0]}, cols={A.shape[1]})")
    for label, factor in zip(labels, factors):
        print(f"{label} ({factor.shape[0]}x{factor.shape[1]}):")
        print_array(factor)
    print(f"Rank: {rank_of_matrix(A)}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    model, input_path, error_detail, show_help = parse_arguments(argv)
    if show_help:
        print(usage_text())
        return 0
    if error_detail is not None:
        return usage_error(error_detail)

    if model is None and input_path is None:
        return usage_error("--model and --input are required")
    if model is None:
        return usage_error("--model is required")
    if input_path is None:
        return usage_error("--input is required")

    code = model.upper()
    if code not in ALGORITHMS:
        return usage_error(
            f"unknown algorithm '{model}'; valid options are {', '.join(ALGORITHMS.keys())}"
        )

    data_manager = DataManager()
    resolved_path = data_manager.resolve(input_path)

    try:
        A = load_array(resolved_path, code)
    except FileNotFoundError:
        print(f"Error: input file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file '{input_path}' is not a valid text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1

    name, func, labels = ALGORITHMS[code]
    try:
        factors = func(A)
    except ValueError as exc:
        print(f"Error: cannot apply {code} to this matrix: {exc}", file=sys.stderr)
        return 1

    print_result(code, name, factors, labels, resolved_path, A)
    return 0


if __name__ == "__main__":
    sys.exit(main())
