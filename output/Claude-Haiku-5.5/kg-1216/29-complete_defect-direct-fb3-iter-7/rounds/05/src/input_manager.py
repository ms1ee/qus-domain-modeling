"""Command parsing, shortcut expansion, command history and input validation."""

from __future__ import annotations

from typing import Callable

from path_planner import MAP_SIZE

COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit")

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

COORDINATE_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Reads, expands, records and validates user input."""

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[[str], None] = print) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print messages (defaults to ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history: list[str] = []

    def read_line(self, prompt: str = "> ") -> str:
        """Read a command line, expanding '!!' and '!n' history references.

        Raises:
            ValueError: If a history reference cannot be resolved.
            EOFError: If input is closed.
        """
        raw = self._reader(prompt).strip()
        line = self.expand_history(raw)
        if line:
            self.history.append(line)
        return line

    def expand_history(self, raw: str) -> str:
        """Expand '!!' (last command) or '!n' (n-th command) references."""
        if raw == "!!":
            if not self.history:
                raise ValueError("No previous command in history")
            return self.history[-1]
        if raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"History entry {index} does not exist")
            return self.history[index - 1]
        return raw

    def parse(self, line: str) -> tuple[str, list[str]]:
        """Split a command line into a canonical command name and arguments.

        Returns:
            (command, args). An empty line yields ("", []).

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        command = SHORTCUTS.get(word, word)
        if command not in COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinate(text: str) -> int:
        """Convert text to a map coordinate.

        Raises:
            ValueError: If the text is not an integer or is outside 0-800.
        """
        try:
            value = int(str(text).strip())
        except (TypeError, ValueError):
            raise ValueError(f"'{text}' is not an integer") from None
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{value} is outside the valid range 0-{MAP_SIZE}")
        return value

    def validate_coordinates(self, values: list[str]) -> list[int]:
        """Validate exactly four coordinate tokens.

        Raises:
            ValueError: If the count is wrong or any token is invalid.
        """
        if len(values) != 4:
            raise ValueError(f"Expected 4 integers [restaurant_x restaurant_y customer_x customer_y], "
                             f"got {len(values)}")
        return [self.parse_coordinate(v) for v in values]

    def resolve_order_coordinates(self, args: list[str]) -> list[int]:
        """Return order coordinates from command arguments or interactive prompts.

        If arguments are supplied they must be exactly four valid integers;
        otherwise each value is requested with validation and re-prompting.

        Raises:
            ValueError: If the user cancels with 'cancel' or 'c'.
        """
        if args:
            return self.validate_coordinates(args)
        return self.read_order_coordinates()

    def read_order_coordinates(self) -> list[int]:
        """Prompt for the four order coordinates, re-prompting on invalid input.

        Raises:
            ValueError: If the user types 'cancel'.
            EOFError: If input is closed.
        """
        values: list[int] = []
        while len(values) < 4:
            label = COORDINATE_LABELS[len(values)]
            raw = self._reader(f"Enter {label} (0-{MAP_SIZE}, or 'cancel'): ").strip()
            if raw.lower() in ("cancel", "c"):
                raise ValueError("Order entry cancelled")
            try:
                values.append(self.parse_coordinate(raw))
            except ValueError as exc:
                self._writer(f"Invalid input: {exc}. Please try again.")
        return values
