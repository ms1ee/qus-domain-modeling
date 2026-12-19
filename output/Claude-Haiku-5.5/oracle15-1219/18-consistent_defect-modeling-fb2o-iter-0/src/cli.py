"""Command-line argument parsing."""

from dataclasses import dataclass
from typing import List, Optional

from utils.matrixFromFile import SUPPORTED_MODELS


class UsageError(Exception):
    """Raised when command-line arguments are invalid."""


@dataclass
class CommandLineArguments:
    model: Optional[str] = None
    inputPath: Optional[str] = None


class CommandLineParser:
    """Parses `python main.py [--model ALGORITHM] [--input FILE_PATH]`."""

    def __init__(self):
        self.usageText = (
            "Usage: python main.py [--model ALGORITHM] [--input FILE_PATH]\n"
            "\n"
            "Options:\n"
            "  --model ALGORITHM   Decomposition algorithm: "
            + ", ".join(SUPPORTED_MODELS) + "\n"
            "  --input FILE_PATH   Path to a matrix TXT file (space-separated values;\n"
            "                      lines starting with '#' are comments)\n"
            "  -h, --help          Show this help message and exit\n"
            "\n"
            "If --input is omitted, the default matrix file in the data directory is used.\n"
        )

    def parse(self, argv: List[str]) -> CommandLineArguments:
        args = CommandLineArguments()
        i = 0
        while i < len(argv):
            token = argv[i]
            if token in ("-h", "--help"):
                raise UsageError("__help__")
            name, value = token, None
            if token.startswith("--") and "=" in token:
                name, value = token.split("=", 1)
            if name in ("--model", "--input"):
                if value is None:
                    if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                        raise UsageError(f"Missing value for {name}.")
                    value = argv[i + 1]
                    i += 1
                if name == "--model":
                    if args.model is not None:
                        raise UsageError("--model specified more than once.")
                    args.model = value
                else:
                    if args.inputPath is not None:
                        raise UsageError("--input specified more than once.")
                    args.inputPath = value
            else:
                raise UsageError(f"Unrecognized argument: '{token}'.")
            i += 1

        if args.model is None:
            raise UsageError("Missing required option --model.")
        if args.model.upper() not in SUPPORTED_MODELS:
            raise UsageError(
                f"Invalid model '{args.model}'. Choose from: {', '.join(SUPPORTED_MODELS)}."
            )
        args.model = args.model.upper()
        return args
