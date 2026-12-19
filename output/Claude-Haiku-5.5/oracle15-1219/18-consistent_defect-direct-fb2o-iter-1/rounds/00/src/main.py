import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  ALGORITHM  one of: LU, QR, HR, GR, URV (default: LU)\n"
    "  --input  FILE_PATH  matrix data file (default: data/<ALGORITHM>.csv)"
)

# model name -> (decomposition function, output labels in return order)
DECOMPOSITIONS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


class _UsageParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="python main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=SUPPORTED_MODELS,
        default="LU",
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR, URV (default: LU)",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="matrix data file path (default: data/<ALGORITHM>.csv)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    model = args.model
    input_path = args.input if args.input is not None else default_data_path(model)

    try:
        A = load_array(input_path, model)
    except FileNotFoundError:
        print(f"Error: file not found: '{input_path}'", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: '{input_path}'", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading '{input_path}'", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file '{input_path}' is not a valid text file", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in '{input_path}': {exc}", file=sys.stderr)
        return 1

    func, labels = DECOMPOSITIONS[model]
    try:
        results = func(A)
    except ValueError as exc:
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input shape: {A.shape[0]} x {A.shape[1]}")
    for label, matrix in zip(labels, results):
        print(f"{label}:")
        print_array(matrix)
        print()

    print(f"Rank: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
