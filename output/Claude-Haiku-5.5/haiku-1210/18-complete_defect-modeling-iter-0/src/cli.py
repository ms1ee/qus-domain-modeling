"""Command line interface for the Matrix Decomposition Toolkit."""
import sys

from model.algorithms import SUPPORTED_MODELS
from service import DecompositionService
from utils.auxiliary import print_array
from utils.datastore import DataManager


USAGE = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR or URV (required)\n"
    "  --input FILE_PATH   Matrix data file (TXT). Defaults to the data store path.\n"
    "  -h, --help          Show this usage message\n"
    "\n"
    "Data file format: whitespace- or comma-separated numbers, one matrix row per line.\n"
    "Lines starting with '#' and blank lines are ignored."
)


class CommandLineInterface:
    """Parses command line arguments and drives the decomposition service."""

    def __init__(self, argv=None, out=None, err=None):
        self.argv = list(argv) if argv is not None else []
        self.modelName = None
        self.inputFilePath = None
        self.out = out if out is not None else sys.stdout
        self.err = err if err is not None else sys.stderr
        self.service = DecompositionService()

    # ------------------------------------------------------------------ #
    # Argument parsing
    # ------------------------------------------------------------------ #
    def parse(self):
        """Parse arguments. Raises ValueError with a message on invalid input.

        Returns True if help was requested, False otherwise.
        """
        args = self.argv
        i = 0
        help_requested = False
        while i < len(args):
            arg = args[i]
            if arg in ("-h", "--help"):
                help_requested = True
                i += 1
            elif arg == "--model" or arg == "--input":
                if i + 1 >= len(args) or args[i + 1].startswith("--"):
                    raise ValueError(f"Missing value for {arg}.")
                value = args[i + 1]
                if arg == "--model":
                    self.modelName = value
                else:
                    self.inputFilePath = value
                i += 2
            elif arg.startswith("--model="):
                self.modelName = arg.split("=", 1)[1]
                i += 1
            elif arg.startswith("--input="):
                self.inputFilePath = arg.split("=", 1)[1]
                i += 1
            else:
                raise ValueError(f"Unrecognized argument: {arg}")

        if help_requested:
            return True

        if self.modelName is None:
            raise ValueError("The --model option is required.")
        if self.modelName.upper() not in SUPPORTED_MODELS:
            raise ValueError(
                f"Unsupported algorithm '{self.modelName}'. "
                f"Supported values: {', '.join(SUPPORTED_MODELS)}."
            )
        self.modelName = self.modelName.upper()
        if self.inputFilePath is not None and self.inputFilePath.strip() == "":
            raise ValueError("The --input path must not be empty.")
        return False

    # ------------------------------------------------------------------ #
    # Execution
    # ------------------------------------------------------------------ #
    def run(self):
        """Run the CLI. Returns a process exit code."""
        try:
            wants_help = self.parse()
        except ValueError as exc:
            self._error(str(exc), show_usage=True)
            return 2

        if wants_help:
            self.out.write(USAGE + "\n")
            return 0

        manager = DataManager(self.inputFilePath)
        try:
            matrix = manager.load(self.modelName)
        except FileNotFoundError as exc:
            self._error(f"File error: {exc}")
            return 1
        except OSError as exc:
            self._error(f"File error: cannot read input file: {exc}")
            return 1
        except ValueError as exc:
            self._error(f"Data error: {exc}")
            return 1

        try:
            result = self.service.decompose(self.modelName, matrix)
        except ValueError as exc:
            self._error(f"Computation error: {exc}")
            return 1

        self._print_result(result, matrix)
        return 0

    def _print_result(self, result, matrix):
        from utils.auxiliary import rank_of_matrix  # local import keeps header light
        self.out.write(f"Algorithm: {result.algorithmName}\n")
        for label, factor in result.factors.items():
            self.out.write(f"{label}:\n")
            _write_array(self.out, factor)
        self.out.write(f"Rank: {result.rank}\n")

    def _error(self, message, show_usage=False):
        self.err.write(f"Error: {message}\n")
        if show_usage:
            self.err.write(USAGE + "\n")


def _write_array(stream, array):
    """Write array values using print_array's formatting to the given stream."""
    import io
    buffer = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = buffer
        print_array(array)
    finally:
        sys.stdout = old_stdout
    stream.write(buffer.getvalue())
