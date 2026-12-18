"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]
"""

import argparse
import sys

from service import DecompositionService
from utils.matrixFromFile import load_array, get_default_data_path, SUPPORTED_MODELS
from utils.auxiliary import print_array, rank_of_matrix

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit.",
        epilog="Algorithms: " + ", ".join(SUPPORTED_MODELS),
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default=None,
        help="decomposition algorithm (LU, QR, HR, GR, URV)",
    )
    parser.add_argument(
        "--input",
        default=None,
        dest="input_path",
        metavar="FILE_PATH",
        help="matrix data file (whitespace-separated values; '#' comment lines allowed)",
    )
    return parser


def _usage_error(parser, message):
    parser.print_usage(sys.stderr)
    sys.stderr.write("Error: %s\n" % message)
    sys.stderr.write("Run 'python main.py -h' for help.\n")
    return 2


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    service = DecompositionService()
    supported = service.supported_algorithm_names

    if args.model is None:
        return _usage_error(parser, "--model is required (one of %s)" % ", ".join(supported))
    if args.model not in supported:
        return _usage_error(
            parser,
            "invalid --model %r (choose from %s)" % (args.model, ", ".join(supported)),
        )

    input_path = args.input_path if args.input_path is not None else get_default_data_path()

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        sys.stderr.write("Error: file not found: %s\n" % input_path)
        return 1
    except IsADirectoryError:
        sys.stderr.write("Error: path is a directory, not a file: %s\n" % input_path)
        return 1
    except PermissionError:
        sys.stderr.write("Error: permission denied reading file: %s\n" % input_path)
        return 1
    except OSError as exc:
        sys.stderr.write("Error: cannot read file %s: %s\n" % (input_path, exc.strerror or exc))
        return 1
    except ValueError as exc:
        sys.stderr.write("Error: invalid matrix data in %s: %s\n" % (input_path, exc))
        return 1

    try:
        result = service.decompose(args.model, A)
    except (ValueError, ArithmeticError) as exc:
        sys.stderr.write("Error: decomposition failed: %s\n" % exc)
        return 1

    print("Algorithm: %s" % result.algorithmName)
    print("Input: %s (%d x %d)" % (input_path, A.shape[0], A.shape[1]))
    for label, factor in zip(result.factorNames, result.factors):
        print("%s (%d x %d):" % (label, factor.shape[0], factor.shape[1]))
        print_array(factor)
    print("Rank: %d" % rank_of_matrix(A))
    print("Verified: %s" % ("yes" if result.isVerified else "no"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
