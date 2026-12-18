import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, VALID_MODELS
from utils.auxiliary import print_array, print_array_full, rank_of_matrix


# model name -> (decomposition function, output labels in return order)
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _Parser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.print_help(sys.stderr)
        self.exit(2, f"\nerror: {message}\n")


def build_parser():
    parser = _Parser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=VALID_MODELS,
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (space- or comma-separated; "
             "'#' lines and blank lines are ignored). "
             "Defaults to the data file for the chosen algorithm.",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    path = args.input if args.input else default_data_path(args.model)

    try:
        A = load_array(path, args.model)
    except FileNotFoundError:
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: {path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not a valid text file: {path}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"Error: cannot read file {path}: {e.strerror or e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"Error: invalid matrix data in {path}: {e}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[args.model]

    try:
        results = func(A)
    except ValueError as e:
        print(f"Error: {args.model} decomposition failed: {e}", file=sys.stderr)
        return 1

    if not isinstance(results, tuple):
        results = (results,)

    print(f"Algorithm: {args.model}")
    print(f"Input file: {path}")
    print("\nInput matrix A:")
    print_array(A)

    for label, M in zip(labels, results):
        print(f"\n{label}:")
        print_array(M)

    rank = rank_of_matrix(A)
    print(f"\nRank of A: {rank}")
    print("\nFull-precision output:")
    print("A:")
    print_array_full(A)
    for label, M in zip(labels, results):
        print(f"{label}:")
        print_array_full(M)

    return 0


if __name__ == "__main__":
    sys.exit(main())
