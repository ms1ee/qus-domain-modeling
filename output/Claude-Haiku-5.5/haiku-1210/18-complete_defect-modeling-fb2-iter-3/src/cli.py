import sys

import numpy as np

from service.decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_path_manager import DataPathManager
from utils.matrixFromFile import load_array


class UsageError(Exception):
    """Raised when command-line parameters are invalid."""


def usage_text(codes):
    model_choices = ",".join(codes)
    return (
        "usage: python main.py [--model {%s}] [--input FILE_PATH]\n"
        "  --model   decomposition algorithm (%s); all algorithms run if omitted\n"
        "  --input   matrix data file (TXT); defaults to the data/matrix.txt file"
        % (model_choices, ", ".join(codes))
    )


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition service."""

    def __init__(self, service=None, data_path_manager=None):
        self.service = service if service is not None else DecompositionService()
        self.data_path_manager = (
            data_path_manager if data_path_manager is not None else DataPathManager()
        )

    def parse_arguments(self, argv):
        """Return (modelOption, inputPath). Either may be None if omitted."""
        model = None
        input_path = None
        codes = self.service.supported_algorithm_codes
        i = 0
        while i < len(argv):
            arg = argv[i]
            name, value = arg, None
            if arg.startswith("--") and "=" in arg:
                name, value = arg.split("=", 1)
            if name in ("--model", "--input"):
                if value is None:
                    i += 1
                    if i >= len(argv) or argv[i].startswith("--"):
                        raise UsageError("option %s requires a value" % name)
                    value = argv[i]
                if name == "--model":
                    code = value.strip().upper()
                    if code not in codes:
                        raise UsageError(
                            "invalid model '%s'; choose one of: %s"
                            % (value, ", ".join(codes))
                        )
                    model = code
                else:
                    if not value.strip():
                        raise UsageError("input file path must not be empty")
                    input_path = value
            else:
                raise UsageError("unrecognized argument '%s'" % arg)
            i += 1
        return model, input_path

    def _resolve_input(self, input_path):
        if input_path is None:
            return self.data_path_manager.default_input_file()
        return self.data_path_manager.resolve(input_path)

    def run(self, argv):
        codes = self.service.supported_algorithm_codes
        if any(a in ("-h", "--help") for a in argv):
            print(usage_text(codes))
            return 0

        try:
            model, input_path = self.parse_arguments(argv)
        except UsageError as exc:
            print("error: %s" % exc, file=sys.stderr)
            print(usage_text(codes), file=sys.stderr)
            return 2

        path = self._resolve_input(input_path)
        selected = [model] if model else list(codes)
        status = 0

        for code in selected:
            try:
                A = load_array(path, code)
            except FileNotFoundError:
                print("error: matrix file not found: %s" % path, file=sys.stderr)
                return 1
            except OSError as exc:
                print("error: cannot read matrix file '%s': %s"
                      % (path, exc.strerror or exc), file=sys.stderr)
                return 1
            except ValueError as exc:
                print("error: invalid matrix data in '%s': %s" % (path, exc),
                      file=sys.stderr)
                status = 1
                continue

            print("Input matrix A (%d x %d):" % A.shape)
            print_array(A)
            print("Rank of A: %d" % rank_of_matrix(A))
            print()

            try:
                result = self.service.decompose(code, A)
            except (ValueError, np.linalg.LinAlgError) as exc:
                print("error: %s failed: %s" % (code, exc), file=sys.stderr)
                status = 1
                continue

            print("=== %s: %s ===" % (result.algorithm_code, result.name))
            for label, factor in zip(result.factor_labels, result.factors):
                print("%s =" % label)
                print_array(factor)
            print("Verification (reconstruction matches A): %s"
                  % ("passed" if result.verified else "FAILED"))
            print()

            if not result.verified:
                status = 1

        return status
