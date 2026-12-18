"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import List, Tuple

from order import validate_coordinates

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick", "save",
    "history", "help", "quit", "exit",
}

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads and validates user commands.

    Attributes:
        prompt: Text shown before each command.
        history: List of accepted command lines. ``!!`` repeats the last one.
    """

    def __init__(self, prompt: str = "dispatch> "):
        """Create the input manager.

        Args:
            prompt: Prompt string displayed to the user.
        """
        self.prompt = prompt
        self.history: List[str] = []

    def read_line(self) -> str:
        """Read one raw line from standard input."""
        return input(self.prompt)

    def read_text(self, message: str) -> str:
        """Read a raw line after showing ``message``."""
        return input(message)

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Parse a command line into a canonical command and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)``; command is "" for an empty line.

        Raises:
            ValueError: If the command is unknown or there is no history.
        """
        stripped = line.strip()
        if not stripped:
            return "", []
        if stripped == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            stripped = self.history[-1]
        parts = stripped.split()
        name = parts[0].lower()
        command = ALIASES.get(name, name)
        if command not in COMMANDS:
            raise ValueError(f"Unknown command '{parts[0]}'. Type 'help'.")
        self.history.append(stripped)
        return command, parts[1:]

    def parse_coordinates(self, args: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts space- or comma-separated tokens.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens: List[str] = []
        for arg in args:
            tokens.extend(arg.replace(",", " ").split())
        return validate_coordinates(tokens)
