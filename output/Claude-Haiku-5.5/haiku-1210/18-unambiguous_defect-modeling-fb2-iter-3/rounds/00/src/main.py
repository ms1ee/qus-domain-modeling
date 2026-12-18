"""Command-line entry point for the matrix decomposition toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

ALGORITHM is one of LU, QR, HR, GR, URV.
"""

import argparse
import sys

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array, default_input_path, VALID_MODELS
from utils.auxiliary import print_array, rank_of_matrix

# Registry of algorithms: name -> (function, factor labels).
# New algorithms can be added here without changing the CLI interface.
ALGORITHMS = {
    "LU": (LU_factorization, ("L", "U", "P")),
    "QR": (gram_schmidt, ("Q", "R")),
    "HR": (householder_reflection, ("Q", "R")),
    "GR": (givens_rotation, ("Q", "R")),
    "URV": (URV_factorization, ("U", "R", "V")),
}

USAGE = "python main.py [--model ALGORITHM] [--input FILE_PATH]"


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that prints usage instructions on invalid parameters."""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"error: {message}\n")
        sys.stderr.write(f"Run with --help for details. Usage: {USAGE}\n")
        sys.exit(2)


def build_parser():
    parser = _Parser(
        prog="main.py",
        description="Matrix decomposition toolkit: LU, QR, HR, GR and URV.",
        epilog=f"Usage: {USAGE}",
    )
    parser.add_argument(
        "--model",
        "-m",
        required=True,
        choices=list(ALGORITHMS.keys()),
        metavar="ALGORITHM",
        help="decomposition algorithm: LU, QR, HR, GR or URV",
    )
    parser.add_argument(
        "--input",
        "-i",
        default=None,
        metavar="FILE_PATH",
        help="path to matrix TXT file (default: data/matrix.txt)",
    )
    return parser


def run(model, input_path):
    """Run the selected decomposition and print the results.

    Returns a process exit code.
    """
    if model not in ALGORITHMS:
        print(f"error: unknown model '{model}'", file=sys.stderr)
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 2

    if input_path is None:
        input_path = default_input_path()

    try:
        A = load_array(input_path, model)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except PermissionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: cannot read input file '{input_path}': {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: invalid matrix data: {exc}", file=sys.stderr)
        return 1

    func, labels = ALGORITHMS[model]

    print(f"Algorithm: {model}")
    print(f"Input file: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")

    try:
        factors = func(A)
    except ValueError as exc:
        print(f"error: decomposition failed: {exc}", file=sys.stderr)
        return 1

    for label, factor in zip(labels, factors):
        print(f"{label} ({factor.shape[0]} x {factor.shape[1]}):")
        print_array(factor)
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args.model, args.input)


if __name__ == "__main__":
    sys.exit(main())
