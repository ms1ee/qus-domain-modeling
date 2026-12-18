"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV.
"""

import argparse
import os
import sys

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402
from utils.data_store import DataStore  # noqa: E402

USAGE = "usage: python main.py [--model {LU,QR,HR,GR,URV}] [--input FILE_PATH]"

# Registry of algorithms: name -> (function, names of returned factors).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}


class UsageError(Exception):
    """Raised for invalid command-line parameters."""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        add_help=True,
    )
    parser.add_argument(
        "--model",
        default="LU",
        type=str,
        help="Decomposition algorithm: LU, QR, HR, GR or URV (default: LU).",
    )
    parser.add_argument(
        "--input",
        default=None,
        type=str,
        help="Path to a TXT matrix file (space-separated values). "
             "Relative names are looked up in the default data store.",
    )
    return parser


def run(model, input_path):
    model = model.upper()
    if model not in ALGORITHMS:
        raise UsageError(
            f"Invalid model '{model}'. Choose from: {', '.join(ALGORITHMS)}."
        )

    store = DataStore()
    if input_path is None:
        path = store.default_input_path()
    else:
        path = store.resolve(input_path)

    A = load_array(path, model)

    func, names = ALGORITHMS[model]
    factors = func(A)

    print(f"Algorithm: {model}")
    print(f"Input matrix: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")
    for name, factor in zip(names, factors):
        print(f"{name} =")
        print_array(factor)
    return 0


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    try:
        return run(args.model, args.input)
    except UsageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"Error: file not found: {args.input or DataStore().default_input_path()}",
              file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: path is a directory, not a file: {args.input}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {args.input}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: file is not valid UTF-8 text: {args.input}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: could not read file: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
