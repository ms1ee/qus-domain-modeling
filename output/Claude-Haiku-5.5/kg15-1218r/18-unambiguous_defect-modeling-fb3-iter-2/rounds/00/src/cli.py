"""Command-line interface for the Matrix Decomposition Toolkit."""

import argparse
import sys

from service.decomposition_service import DecompositionService
from utils.data_manager import DataManager
from utils.auxiliary import format_array, rank_of_matrix


USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  Decomposition algorithm: LU, QR, HR, GR, URV\n"
    "           LU  - LU decomposition with partial pivoting (PA = LU)\n"
    "           QR  - QR decomposition based on Gram-Schmidt\n"
    "           HR  - Orthogonal reduction based on Householder Reduction\n"
    "           GR  - Orthogonal reduction based on Givens Reduction\n"
    "           URV - URV decomposition (A = U R V^T)\n"
    "  --input  Path to a TXT matrix file (values separated by spaces, commas or\n"
    "           semicolons; lines starting with '#' are comments; blank lines are ignored).\n"
    "           If omitted, the default data file is used.\n"
)


class _UsageArgumentParser(argparse.ArgumentParser):
    """Argument parser that prints usage instructions on invalid parameters."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n{USAGE_TEXT}")
        raise SystemExit(2)


def _build_parser():
    parser = _UsageArgumentParser(add_help=False)
    parser.add_argument("--model", default=None)
    parser.add_argument("--input", dest="input_path", default=None)
    parser.add_argument("-h", "--help", action="store_true")
    return parser


def main(argv=None):
    """Run the CLI. Returns a process exit code."""
    if argv is None:
        argv = sys.argv[1:]

    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if exc.code is not None else 2

    if args.help:
        print(USAGE_TEXT)
        return 0

    service = DecompositionService()
    valid_models = service.registeredAlgorithmNames

    if args.model is None:
        sys.stderr.write("Error: --model is required.\n" + USAGE_TEXT)
        return 2

    model = args.model.strip().upper()
    if model not in valid_models:
        sys.stderr.write(
            f"Error: invalid model '{args.model}'. Valid options: {', '.join(valid_models)}.\n"
            + USAGE_TEXT
        )
        return 2

    data_manager = DataManager()
    try:
        matrix = data_manager.load_matrix(model, args.input_path)
    except FileNotFoundError as exc:
        sys.stderr.write(f"Error: file not found: {exc.filename or args.input_path}\n")
        return 1
    except IsADirectoryError:
        sys.stderr.write(f"Error: path is a directory, not a file: {args.input_path}\n")
        return 1
    except PermissionError:
        sys.stderr.write(f"Error: permission denied when reading: {args.input_path}\n")
        return 1
    except OSError as exc:
        sys.stderr.write(f"Error: could not read file: {exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"Error: invalid matrix data: {exc}\n")
        return 1

    try:
        result = service.run(model, matrix)
    except ValueError as exc:
        sys.stderr.write(f"Error: decomposition failed: {exc}\n")
        return 1

    rows, cols = matrix.shape
    print(f"Algorithm: {result.algorithmName}")
    print(f"Input matrix ({rows} x {cols}):")
    print(format_array(matrix))
    print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
    print()
    for name, factor in zip(result.factorNames, result.factors):
        fr, fc = factor.shape
        print(f"{name} ({fr} x {fc}):")
        print(format_array(factor))
        print()
    return 0
