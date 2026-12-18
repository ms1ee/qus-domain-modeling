"""Command parsing, validation and line input handling."""

import logging
import re
from typing import Callable, List, Optional, Tuple

from grid import validate_coordinate

try:  # readline is available on Unix-like systems and gives history/shortcuts
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")

COMMANDS = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "check": "check",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputError(ValueError):
    """Raised when user input does not satisfy the expected format."""


class UnknownCommandError(ValueError):
    """Raised when the user enters an unknown command."""


class InputManager:
    """Reads, records and parses user commands and coordinates."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.history: List[str] = []

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one raw command line; EOF is treated as ``quit``.

        Returns:
            The stripped input line (possibly empty).
        """
        try:
            line = self._input(prompt)
        except EOFError:
            return "quit"
        line = line.strip()
        if line:
            self.history.append(line)
            if readline is not None:
                try:
                    readline.add_history(line)
                except Exception:  # pragma: no cover
                    pass
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command and its arguments.

        Returns:
            ``(command, args)``; ``command`` is "" for a blank line.

        Raises:
            UnknownCommandError: If the command is not recognised.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        command = COMMANDS.get(name)
        if command is None:
            raise UnknownCommandError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
            )
        return command, tokens[1:]

    def parse_coordinates(self, text: str) -> List[int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Input like ``"100 100 200 200"``.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        if len(tokens) != 4:
            raise InputError(
                f"Expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        names = ["restaurant_x", "restaurant_y", "customer_x", "customer_y"]
        values: List[int] = []
        for token, name in zip(tokens, names):
            try:
                number = int(token)
            except ValueError:
                raise InputError(f"{name} must be an integer, got '{token}'") from None
            try:
                values.append(validate_coordinate(number, name))
            except ValueError as exc:
                raise InputError(str(exc)) from None
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for the four coordinates until valid or cancelled.

        Returns:
            The validated coordinates, or None if the user cancelled by
            entering a blank line.
        """
        while True:
            text = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800, blank to cancel): "
            )
            if not text.strip():
                return None
            try:
                return self.parse_coordinates(text)
            except InputError as exc:
                print(f"Input error: {exc}. Please try again.")
