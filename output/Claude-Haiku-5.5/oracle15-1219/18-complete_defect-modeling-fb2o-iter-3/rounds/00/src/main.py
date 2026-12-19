"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV
    --input  path to a TXT file containing the matrix
"""

import argparse
import os
import sys

# Make sure sibling packages are importable when run from any directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from decomposition_service import DecompositionService  # noqa: E402
from utils.matrixFromFile import load_array, SUPPORTED_MODELS  # noqa: E402
from utils.auxiliary import print_array, rank_of_matrix  # noqa: E402

USAGE = "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _UsageParser(argparse.ArgumentParser):
    """ArgumentParser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("error: %s\n" % message)
        sys.stderr.write(
            "Supported models: %s\n" % ", ".join(SUPPORTED_MODELS)
        )
        sys.exit(2)


def build_parser():
    parser = _UsageParser(
        prog="main.py",
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        metavar="ALGORITHM",
        default=None,
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        metavar="FILE_PATH",
        default=None,
        help="path to the matrix data file (TXT)",
    )
    return parser


def print_result(result, A):
    print("Algorithm: %s" % result.algorithm_name)
    print("Input matrix (rank = %d):" % rank_of_matrix(A))
    print_array(A)
    for label, factor in zip(result.factor_names, result.factors):
        print("")
        print("%s (rank = %d):" % (label, rank_of_matrix(factor)))
        print_array(factor)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.model is None or args.input is None:
        parser.print_usage(sys.stderr)
        sys.stderr.write(
            "error: both --model and --input are required\n"
        )
        return 2

    model = args.model.upper()
    if model not in SUPPORTED_MODELS:
        parser.print_usage(sys.stderr)
        sys.stderr.write(
            "error: unsupported model '%s'. Supported models: %s\n"
            % (args.model, ", ".join(SUPPORTED_MODELS))
        )
        return 2

    try:
        A = load_array(args.input, model)
    except FileNotFoundError as e:
        print("File error: %s" % e, file=sys.stderr)
        return 1
    except IsADirectoryError as e:
        print("File error: %s" % e, file=sys.stderr)
        return 1
    except PermissionError as e:
        print("File error: %s" % e, file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print("Data error: %s" % e, file=sys.stderr)
        return 1

    try:
        service = DecompositionService()
        result = service.decompose(model, A)
    except (ValueError, np.linalg.LinAlgError) if False else Exception as e:  # noqa: E501
        print("Decomposition error: %s" % e, file=sys.stderr)
        return 1

    print_result(result, A)
    return 0


if __name__ == "__main__":
    sys.exit(main())
