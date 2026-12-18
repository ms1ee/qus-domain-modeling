"""Command-line interface for the Matrix Decomposition Toolkit."""

import sys
from dataclasses import dataclass

from service import DecompositionService
from utils.matrixFromFile import load_array, SUPPORTED_MODELS
from utils.auxiliary import print_array

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "\n"
    "Options:\n"
    "  --model ALGORITHM   Decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   Path to a matrix TXT file (space- or comma-separated values;\n"
    "                      lines starting with '#' are comments)\n"
    "  -h, --help          Show this help message and exit\n"
    "\n"
    "Example:\n"
    "  python main.py --model LU --input matrix.txt\n"
)


@dataclass
class CommandLineArguments:
    model: str = None
    inputFilePath: str = None


class CommandLineInterface:
    """Parses arguments, runs the decomposition service and reports results."""

    def __init__(self):
        self.usageText = USAGE_TEXT
        self.service = DecompositionService()

    def parse(self, argv):
        """Parse argv (without program name) into CommandLineArguments.

        Raises ValueError on invalid parameters. Returns None if help was requested.
        """
        args = CommandLineArguments()
        i = 0
        while i < len(argv):
            token = argv[i]
            if token in ("-h", "--help"):
                return None
            if token.startswith("--model") or token.startswith("--input"):
                if "=" in token:
                    key, value = token.split("=", 1)
                else:
                    key = token
                    if i + 1 >= len(argv):
                        raise ValueError("Missing value for %s" % key)
                    value = argv[i + 1]
                    i += 1
                if key == "--model":
                    args.model = value
                elif key == "--input":
                    args.inputFilePath = value
                else:
                    raise ValueError("Unknown option: %s" % key)
            else:
                raise ValueError("Unexpected argument: %s" % token)
            i += 1
        return args

    def run(self, argv):
        """Run the CLI. Returns a process exit code."""
        if not argv:
            print(self.usageText)
            return 1
        try:
            args = self.parse(argv)
        except ValueError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            print(self.usageText, file=sys.stderr)
            return 2

        if args is None:
            print(self.usageText)
            return 0

        if not args.model or not args.inputFilePath:
            print("Error: both --model and --input are required.", file=sys.stderr)
            print(self.usageText, file=sys.stderr)
            return 2

        model = args.model.upper()
        if model not in SUPPORTED_MODELS:
            print(
                "Error: invalid model '%s'. Supported models: %s"
                % (args.model, ", ".join(SUPPORTED_MODELS)),
                file=sys.stderr,
            )
            print(self.usageText, file=sys.stderr)
            return 2

        try:
            A = load_array(args.inputFilePath, model)
        except FileNotFoundError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 3
        except IsADirectoryError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 3
        except PermissionError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 3
        except OSError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 3
        except ValueError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            return 4

        try:
            result = self.service.decompose(model, A)
        except Exception as exc:  # defensive: report algorithm failures clearly
            print("Error: decomposition failed: %s" % exc, file=sys.stderr)
            return 5

        print("Algorithm: %s" % model)
        print("Input matrix (%d x %d):" % A.shape)
        print_array(A)
        print()
        for name, values in result.factors:
            print("%s:" % name)
            print_array(values)
            print()
        print("Rank: %d" % result.rank)
        return 0


def run(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    return CommandLineInterface().run(argv)
