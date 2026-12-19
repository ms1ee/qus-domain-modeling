"""Command-line interface for the matrix decomposition toolkit."""

import sys
from dataclasses import dataclass
from typing import List, Optional

from decomposition_service import DecompositionService
from utils.auxiliary import print_array
from utils.matrixFromFile import DefaultDataPathManager, load_array

USAGE_TEXT = (
    "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
    "  --model ALGORITHM   decomposition algorithm: LU, QR, HR, GR, URV\n"
    "  --input FILE_PATH   matrix data file (values separated by spaces, commas\n"
    "                      or semicolons; '#' starts a comment line)\n"
    "                      default: %s\n"
    "  -h, --help          show this message"
) % DefaultDataPathManager().defaultPath


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


@dataclass
class CommandLineArguments:
    model: Optional[str] = None
    inputPath: Optional[str] = None
    showHelp: bool = False


def parse_arguments(argv: List[str]) -> CommandLineArguments:
    args = CommandLineArguments()
    i = 0
    while i < len(argv):
        token = argv[i]
        if token in ("-h", "--help"):
            args.showHelp = True
            i += 1
            continue
        name, value = token, None
        if token.startswith("--") and "=" in token:
            name, value = token.split("=", 1)
        if name in ("--model", "--input"):
            if value is None:
                if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                    raise UsageError("missing value for %s" % name)
                value = argv[i + 1]
                i += 1
            if not value.strip():
                raise UsageError("empty value for %s" % name)
            if name == "--model":
                args.model = value.strip().upper()
            else:
                args.inputPath = value.strip()
            i += 1
            continue
        raise UsageError("unrecognized argument: %s" % token)
    return args


class CommandLineInterface:
    """Parses arguments, runs the decomposition and prints results."""

    def __init__(self, service: Optional[DecompositionService] = None):
        self.exitCode = 0
        self.service = service if service is not None else DecompositionService()

    def run(self, argv: List[str]) -> int:
        self.exitCode = self._execute(argv)
        return self.exitCode

    def _execute(self, argv: List[str]) -> int:
        try:
            args = parse_arguments(argv)
        except UsageError as exc:
            print("Error: %s" % exc, file=sys.stderr)
            print(USAGE_TEXT, file=sys.stderr)
            return 2

        if args.showHelp:
            print(USAGE_TEXT)
            return 0

        if args.model is None:
            print("Error: --model is required", file=sys.stderr)
            print(USAGE_TEXT, file=sys.stderr)
            return 2

        if not self.service.registry.contains(args.model):
            print("Error: unknown model '%s'" % args.model, file=sys.stderr)
            print(USAGE_TEXT, file=sys.stderr)
            return 2

        try:
            matrix = load_array(args.inputPath, args.model)
        except FileNotFoundError:
            print("Error: input file not found: %s"
                  % (args.inputPath or DefaultDataPathManager().defaultPath),
                  file=sys.stderr)
            return 1
        except OSError as exc:
            print("Error: cannot read input file '%s': %s"
                  % (args.inputPath, exc.strerror or exc), file=sys.stderr)
            return 1
        except ValueError as exc:
            print("Error: invalid matrix data: %s" % exc, file=sys.stderr)
            return 1

        try:
            result = self.service.decompose(args.model, matrix)
        except Exception as exc:  # defensive: report algorithm failures cleanly
            print("Error: decomposition failed: %s" % exc, file=sys.stderr)
            return 1

        algorithm = self.service.registry.get(result.algorithmCode)
        print("Algorithm: %s (%s)" % (algorithm.code, algorithm.fullName))
        print("Input matrix shape: %d x %d" % matrix.shape)
        for name in algorithm.factorNames:
            print("%s:" % name)
            print_array(result.factors[name])
        print("Rank: %d" % result.rank)
        return 0
