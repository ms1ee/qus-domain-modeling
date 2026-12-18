import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from model import ALGORITHMS, OUTPUT_NAMES  # noqa: E402
from utils.matrixFromFile import load_array, default_path  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402


MODEL_CHOICES = list(ALGORITHMS.keys())


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Matrix decomposition toolkit.",
        usage="python main.py [--model ALGORITHM] [--input FILE_PATH]",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        choices=MODEL_CHOICES,
        default=None,
        help="Decomposition algorithm: LU, QR, HR, GR, URV",
    )
    parser.add_argument(
        "--input",
        dest="input",
        default=None,
        metavar="FILE_PATH",
        help="Path to matrix data file (default: data/<ALGORITHM>.txt)",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None:
        parser.print_usage(sys.stderr)
        print(
            "Error: --model is required. Choose one of: " + ", ".join(MODEL_CHOICES),
            file=sys.stderr,
        )
        return 1

    model = args.model
    path = args.input if args.input else default_path(model)

    try:
        A = load_array(path, model)
    except FileNotFoundError:
        print(f"Error: input file not found: {path}", file=sys.stderr)
        return 1
    except IsADirectoryError:
        print(f"Error: input path is a directory, not a file: {path}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"Error: permission denied when reading: {path}", file=sys.stderr)
        return 1
    except UnicodeDecodeError:
        print(f"Error: input file is not a valid text file: {path}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error: cannot read input file {path}: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Error: invalid matrix data in {path}: {exc}", file=sys.stderr)
        return 1

    try:
        results = ALGORITHMS[model](A)
    except ValueError as exc:
        print(f"Error: cannot perform {model} decomposition: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # numerical failures and similar
        print(f"Error: {model} decomposition failed: {exc}", file=sys.stderr)
        return 1

    print(f"Model: {model}")
    print(f"Input: {path}")
    print(f"Matrix shape: {A.shape[0]} x {A.shape[1]}")
    print("Input matrix:")
    print_array(A)

    names = OUTPUT_NAMES[model]
    for name, mat in zip(names, results):
        print(f"{name} =")
        print_array(mat)

    try:
        rank = rank_of_matrix(A)
        print(f"Rank: {rank}")
    except Exception as exc:
        print(f"Error: cannot compute rank: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
