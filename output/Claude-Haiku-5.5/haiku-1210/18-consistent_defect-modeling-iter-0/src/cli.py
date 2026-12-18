import argparse
import os
import sys

import numpy as np

from service.decomposition_service import DecompositionService
from utils.matrixFromFile import load_array
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_manager import DataManager


USAGE = (
    "usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "                      (optional; all algorithms are run when omitted)\n"
    "  --input FILE_PATH   matrix data file, space or comma separated\n"
    "                      (optional; defaults to data/matrix.csv)"
)

# Generic model name used to load the matrix once for shape/rank reporting.
GENERIC_MODEL = "QR"


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


class _UsageArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _print_usage_error(message):
    sys.stderr.write(f"Error: {message}\n{USAGE}\n")


def run(argv):
    """Entry point for the command line interface. Returns an exit code."""
    parser = _UsageArgumentParser(prog="main.py", add_help=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--input", default=None)

    try:
        args = parser.parse_args(argv)
    except UsageError as exc:
        _print_usage_error(str(exc))
        return 2
    except SystemExit as exc:
        # Raised by argparse for --help
        return exc.code if isinstance(exc.code, int) else 0

    service = DecompositionService()
    available = service.registeredAlgorithmNames

    if args.model is not None:
        model = args.model.strip().upper()
        if model not in available:
            _print_usage_error(
                f"unknown algorithm '{args.model}'. Choose from: {', '.join(available)}"
            )
            return 2
        selected = [model]
    else:
        selected = list(available)

    if args.input is not None:
        input_path = args.input
    else:
        input_path = DataManager().resolve_input(None)

    if not os.path.isfile(input_path):
        sys.stderr.write(f"Error: input file not found: {input_path}\n")
        return 1

    try:
        A = load_array(input_path, GENERIC_MODEL)
    except OSError as exc:
        sys.stderr.write(f"Error: cannot read input file '{input_path}': {exc.strerror or exc}\n")
        return 1
    except ValueError as exc:
        sys.stderr.write(f"Error: invalid matrix data: {exc}\n")
        return 1

    print(f"Input: {input_path}")
    print(f"Matrix size: {A.shape[0]} x {A.shape[1]}")
    print(f"Rank: {rank_of_matrix(A)}")

    exit_code = 0
    for name in selected:
        print(f"\n[{name}]")
        try:
            # Reload per algorithm so model-specific checks (e.g. square for LU) apply.
            M = load_array(input_path, name)
            result = service.decompose(name, M)
        except (ValueError, np.linalg.LinAlgError) as exc:
            sys.stderr.write(f"Error: {name} decomposition failed: {exc}\n")
            exit_code = 1
            continue
        except OSError as exc:
            sys.stderr.write(f"Error: cannot read input file '{input_path}': {exc.strerror or exc}\n")
            exit_code = 1
            continue

        for label, factor in result.factors:
            print(f"{label}:")
            print_array(factor)

    return exit_code
