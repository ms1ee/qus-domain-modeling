"""Command-line entry point for the Matrix Decomposition Toolkit.

Usage:
    python main.py [--model ALGORITHM] [--input FILE_PATH]

    --model  LU, QR, HR, GR or URV
    --input  path to a matrix TXT file (defaults to the configured data path)
"""
import sys

from service.decomposition_service import DecompositionService
from utils.auxiliary import print_array, rank_of_matrix
from utils.data_store import default_data_path
from utils.matrixFromFile import load_array


USAGE_MESSAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model  decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input  path to a matrix data file (TXT, values separated by spaces,\n"
    "           tabs, commas or semicolons; lines starting with '#' are ignored)\n"
    "  -h, --help  show this help message\n"
    "Example: python main.py --model LU --input data/matrix.txt"
)


class CommandLineInterface:
    """Parses command-line arguments and drives the decomposition workflow."""

    def __init__(self, argv=None):
        self.argv = list(sys.argv[1:] if argv is None else argv)
        self.modelArgument = None
        self.inputPathArgument = None
        self.service = DecompositionService()

    # ----- error handling -------------------------------------------------
    def _usage_error(self, message):
        print(f"Error: {message}", file=sys.stderr)
        print(USAGE_MESSAGE, file=sys.stderr)
        return 2

    # ----- argument parsing -----------------------------------------------
    def parse_arguments(self):
        """Parse argv. Returns None on success or an exit code on failure/help."""
        args = self.argv
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in ("-h", "--help"):
                print(USAGE_MESSAGE)
                return 0
            if arg.startswith("--model="):
                self.modelArgument = arg.split("=", 1)[1]
            elif arg == "--model":
                if i + 1 >= len(args):
                    return self._usage_error("--model requires a value")
                i += 1
                self.modelArgument = args[i]
            elif arg.startswith("--input="):
                self.inputPathArgument = arg.split("=", 1)[1]
            elif arg == "--input":
                if i + 1 >= len(args):
                    return self._usage_error("--input requires a value")
                i += 1
                self.inputPathArgument = args[i]
            else:
                return self._usage_error(f"unrecognized argument '{arg}'")
            i += 1

        if self.modelArgument is None:
            return self._usage_error("--model is required")

        self.modelArgument = self.modelArgument.strip().upper()
        if self.modelArgument not in self.service.supported_algorithm_names:
            return self._usage_error(
                f"unsupported algorithm '{self.modelArgument}'; choose from "
                + ", ".join(self.service.supported_algorithm_names)
            )

        if self.inputPathArgument is None:
            self.inputPathArgument = default_data_path()
        return None

    # ----- execution --------------------------------------------------------
    def run(self):
        status = self.parse_arguments()
        if status is not None:
            return status

        try:
            matrix = load_array(self.inputPathArgument, self.modelArgument)
        except (OSError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            result = self.service.decompose(self.modelArgument, matrix)
        except (ValueError, Exception) as exc:  # numerical or shape problems
            print(f"Error: decomposition failed: {exc}", file=sys.stderr)
            return 1

        print(f"Algorithm: {result.algorithm_name}")
        print(f"Input file: {self.inputPathArgument}")
        print(f"Input matrix shape: {matrix.shape[0]} x {matrix.shape[1]}")
        print()
        for name, factor in zip(result.factor_names, result.factors):
            print(f"{name} ({factor.shape[0]} x {factor.shape[1]}):")
            print_array(factor)
            print()
        print(f"Rank of input matrix: {rank_of_matrix(matrix)}")
        return 0


def main(argv=None):
    cli = CommandLineInterface(argv)
    return cli.run()


if __name__ == "__main__":
    sys.exit(main())
