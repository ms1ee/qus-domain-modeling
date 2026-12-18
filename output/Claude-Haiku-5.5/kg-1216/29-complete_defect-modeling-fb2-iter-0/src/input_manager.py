"""Command parsing, input validation and command history."""

import logging
from typing import List, Tuple

from path_planner import MAP_SIZE

try:  # Enables arrow-key line editing where available (Unix-like systems).
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "history": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputError(ValueError):
    """Raised when user input is malformed or invalid."""


class InputManager:
    """Parses user commands and validates their arguments."""

    def __init__(self, prompt: str = "dispatch> ") -> None:
        """Create the input manager.

        Args:
            prompt: Prompt shown before each command.
        """
        self.prompt = prompt
        self.command_history: List[str] = []

    def read_line(self) -> str:
        """Read one raw line from standard input."""
        return input(self.prompt)

    @staticmethod
    def _tokens(text: str) -> List[str]:
        """Split text into tokens, ignoring brackets and commas."""
        cleaned = text
        for ch in "[],":
            cleaned = cleaned.replace(ch, " ")
        return cleaned.split()

    def expand_shortcut(self, line: str) -> str:
        """Expand history shortcuts ``!!`` (last command) and ``!n`` (n-th command)."""
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise InputError("no previous command in history")
            return self.command_history[-1]
        if stripped.startswith("!") and stripped[1:].isdigit():
            index = int(stripped[1:])
            if not 1 <= index <= len(self.command_history):
                raise InputError(f"history entry {index} does not exist")
            return self.command_history[index - 1]
        return stripped

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Parse a raw input line into a command name and argument tokens.

        Returns:
            ``(command, args)``. The command is an empty string for a blank line.

        Raises:
            InputError: If the command is unknown.
        """
        expanded = self.expand_shortcut(line)
        tokens = self._tokens(expanded)
        if not tokens:
            return "", []
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise InputError(f"unknown command '{tokens[0]}'. Type 'help' for the list.")
        self.command_history.append(expanded)
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Validate four integer tokens as restaurant and customer coordinates.

        Returns:
            ``((restaurant_x, restaurant_y), (customer_x, customer_y))``.

        Raises:
            InputError: On wrong token count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} out of range 0-{MAP_SIZE}")
            values.append(value)
        return (values[0], values[1]), (values[2], values[3])

    def prompt_coordinates(self) -> Tuple[Tuple[int, int], Tuple[int, int]]:
        """Interactively ask for the four coordinates, re-prompting on error."""
        while True:
            line = input("restaurant_x restaurant_y customer_x customer_y: ")
            try:
                return self.parse_coordinates(self._tokens(line))
            except InputError as exc:
                print(f"Input error: {exc}. Please try again.")

    @staticmethod
    def parse_count(tokens: List[str], default: int = 1, maximum: int = 1000) -> int:
        """Parse an optional positive tick count argument."""
        if not tokens:
            return default
        try:
            count = int(tokens[0])
        except ValueError:
            raise InputError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= maximum:
            raise InputError(f"tick count must be between 1 and {maximum}")
        return count
