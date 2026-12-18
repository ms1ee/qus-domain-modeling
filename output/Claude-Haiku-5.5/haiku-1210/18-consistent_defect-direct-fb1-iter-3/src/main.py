import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from model.LU import LU_factorization  # noqa: E402
from model.Gram_Schmidt import gram_schmidt  # noqa: E402
from model.HouseHold import householder_reflection  # noqa: E402
from model.Givens import givens_rotation  # noqa: E402
from model.URV import URV_factorization  # noqa: E402
from utils.matrixFromFile import load_array, MODEL_NAMES  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Matrix decomposition toolkit.",
        usage=USAGE,
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        choices=MODEL_NAMES,
        metavar="ALGORITHM",
        help="Decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        type=str,
        default=None,
        metavar="FILE_PATH",
        help="Path to the matrix data file (space-separated TXT)",
    )
    return parser


def run_decomposition(model, A):
    """Return a list of (label, matrix) pairs for the chosen algorithm."""
    if model == "LU":
        L, U, P = LU_factorization(A)
        return [("L", L), ("U", U), ("P", P)]
    if model == "QR":
        Q, R = gram_schmidt(A)
        return [("Q", Q), ("R", R)]
    if model == "HR":
        Q, R = householder_reflection(A)
        return [("Q", Q), ("R", R)]
    if model == "GR":
        Q, R = givens_rotation(A)
        return [("Q", Q), ("R", R)]
    if model == "URV":
        U, R, V = URV_factorization(A)
        return [("U", U), ("R", R), ("V", V)]
    raise ValueError(f"Unknown model: {model}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None or args.input is None:
        print("Error: both --model and --input are required.", file=sys.stderr)
        print("Usage: " + USAGE, file=sys.stderr)
        print("  --model  ALGORITHM   one of: " + ", ".join(MODEL_NAMES), file=sys.stderr)
        print("  --input  FILE_PATH   matrix data file", file=sys.stderr)
        return 1

    model = args.model.upper()

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as e:
        print(f"File error: {e}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"File error: '{args.input}' is a directory, not a file.", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"File error: permission denied reading '{args.input}'.", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"File error: '{args.input}' is not a valid text file.", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"File error: cannot read '{args.input}': {e}", file=sys.stderr)
        return 1
    except ValueError as e:
        print(f"Data error: {e}", file=sys.stderr)
        return 1

    try:
        results = run_decomposition(model, A)
    except ValueError as e:
        print(f"Computation error ({model}): {e}", file=sys.stderr)
        return 1

    print(f"Algorithm: {model}")
    print(f"Input matrix shape: {A.shape[0]} x {A.shape[1]}")
    print()
    for label, M in results:
        print(f"{label}:")
        print_array(M)
        print()

    print(f"Rank: {rank_of_matrix(A)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
