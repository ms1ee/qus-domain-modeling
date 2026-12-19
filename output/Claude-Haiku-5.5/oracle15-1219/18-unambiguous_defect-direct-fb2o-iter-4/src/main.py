import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, DEFAULT_DATA_PATH
from utils.auxiliary import print_array, rank_of_matrix


# Registry of decomposition algorithms.
# Each entry maps a model name to (decomposition function, output labels).
# New algorithms can be added here without changing the command-line interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Usage: {USAGE}\n")
        sys.stderr.write(f"Error: {message}\n")
        sys.stderr.write(
            "Available models: " + ", ".join(ALGORITHMS.keys()) + "\n"
        )
        sys.exit(2)


def build_parser():
    parser = UsageArgumentParser(
        description="Matrix decomposition toolkit.",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default="LU",
        help="Decomposition algorithm: LU, QR, HR, GR, URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=DEFAULT_DATA_PATH,
        help=f"Path to matrix data file (default: {DEFAULT_DATA_PATH})",
    )
    return parser


def print_usage_hint():
    print(f"Usage: {USAGE}")
    print("Available models: " + ", ".join(ALGORITHMS.keys()))


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model.upper()
    if model not in ALGORITHMS:
        parser.error(f"unknown model '{args.model}'")

    try:
        A = load_array(args.input, model)
    except FileNotFoundError:
        print(f"Error: input file not found: '{args.input}'")
        print_usage_hint()
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: '{args.input}'")
        print_usage_hint()
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: '{args.input}'")
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: '{args.input}'")
        return 1
    except OSError as exc:
        print(f"Error: could not read '{args.input}': {exc}")
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{args.input}': {exc}")
        return 1

    func, labels = ALGORITHMS[model]

    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: cannot apply {model} decomposition: {exc}")
        return 1

    print(f"Model: {model}")
    print(f"Input file: {args.input}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix A:")
    print_array(A)
    print()

    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
        print()

    print(f"Rank of A: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
