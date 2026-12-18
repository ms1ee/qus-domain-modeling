"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of: LU, QR, HR, GR, URV (default: LU).
"""

import argparse
import sys

from config import DataStorageConfig, DEFAULT_INPUT_FILE
from service import DecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import load_array


USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


def build_parser(algorithm_names):
    """Create the argument parser. Invalid arguments print usage and exit with code 2."""
    parser = argparse.ArgumentParser(
        prog="main.py",
        usage=USAGE,
        description="Matrix decomposition toolkit (LU, QR, HR, GR, URV).",
    )
    parser.add_argument(
        "--model",
        type=str.upper,
        default="LU",
        choices=algorithm_names,
        metavar="ALGORITHM",
        help="decomposition algorithm: %(choices)s (default: LU)",
    )
    parser.add_argument(
        "--input",
        default=None,
        metavar="FILE_PATH",
        help="path to the matrix data file (default: %s in the default data path)"
        % DEFAULT_INPUT_FILE,
    )
    return parser


def print_usage_hint(stream=sys.stdout):
    print("Usage: " + USAGE, file=stream)


def run(argv=None):
    service = DecompositionService()
    parser = build_parser(service.supportedAlgorithmNames)
    args = parser.parse_args(argv)

    config = DataStorageConfig()
    input_path = config.resolve(args.input if args.input else DEFAULT_INPUT_FILE)

    try:
        A = load_array(input_path, args.model)
    except FileNotFoundError:
        print("Error: input file not found: '%s'" % input_path, file=sys.stderr)
        return 1
    except IsADirectoryError:
        print("Error: input path is a directory, not a file: '%s'" % input_path,
              file=sys.stderr)
        return 1
    except PermissionError:
        print("Error: permission denied when reading '%s'" % input_path,
              file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot read input file '%s': %s" % (input_path, exc.strerror or exc),
              file=sys.stderr)
        return 1
    except ValueError as exc:
        print("Error: invalid matrix data in '%s': %s" % (input_path, exc),
              file=sys.stderr)
        print_usage_hint(sys.stderr)
        return 1

    try:
        result = service.decompose(args.model, A)
    except ValueError as exc:
        print("Error: decomposition failed: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:  # numerical failures from numpy
        print("Error: decomposition failed: %s" % exc, file=sys.stderr)
        return 1

    algorithm = service.get_algorithm(args.model)
    print("Algorithm: %s (%s)" % (algorithm.name, algorithm.description))
    print("Input file: %s" % input_path)
    print("Matrix size: %d x %d" % (A.shape[0], A.shape[1]))
    print()
    print("Original matrix A:")
    print_array(A)
    for factor_name in algorithm.factor_names:
        print()
        print("%s:" % factor_name)
        print_array(result.factors[factor_name])
    print()
    print("Rank: %d" % result.computedRank)
    return 0


def main(argv=None):
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
