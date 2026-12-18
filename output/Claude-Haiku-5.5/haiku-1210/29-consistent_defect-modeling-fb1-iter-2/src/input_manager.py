"""Command parsing, input validation and command history."""

from __future__ import annotations

from typing import Callable

from order_model import MAX_INPUT_COORDINATE

COMMAND_ALIASES: dict[str, str] = {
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
    "h?": "help",
    "help": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-1000)
                       Shortcut: s
  status               Show funds, riders and their orders       Shortcut: st
  orders               Show all orders and their metrics         Shortcut: o
  riders               Show every recorded rider status change   Shortcut: r
  map                  Show the ASCII map with riders and orders Shortcut: m
  tick [n]             Advance the simulation by n extra ticks   Shortcut: t
  save [path]          Save state as JSON (default dispatch_state.json)
  history              Show command history
  !!  /  !n            Repeat last command / command number n
  help                 Show this help                            Shortcut: h?
  quit | exit          Exit the program                          Shortcut: q
"""


class InputManager:
    """Parses and validates user commands.

    Attributes:
        command_history: Previously executed command lines, oldest first.
    """

    def __init__(self, max_history: int = 200) -> None:
        """Create the input manager.

        Args:
            max_history: Maximum number of history entries to keep.
        """
        self.command_history: list[str] = []
        self._max_history = max_history

    def resolve(self, raw: str) -> str:
        """Expand history shortcuts (``!!`` and ``!n``).

        Args:
            raw: Raw user input line.

        Returns:
            The command line to execute (stripped).

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        text = raw.strip()
        if text == "!!":
            if not self.command_history:
                raise ValueError("No previous command in history.")
            return self.command_history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"No history entry number {index}.")
            return self.command_history[index - 1]
        return text

    def record(self, line: str) -> None:
        """Append a non-empty command line to the history."""
        if not line:
            return
        self.command_history.append(line)
        if len(self.command_history) > self._max_history:
            del self.command_history[0]

    @staticmethod
    def parse(line: str) -> tuple[str, list[str]]:
        """Split a command line into a canonical command name and arguments.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise ValueError("Empty command.")
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for the list."
            )
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: list[str]) -> list[int]:
        """Validate four integer coordinates in the range 0-1000.

        Commas between values are accepted.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: With a descriptive message on invalid input.
        """
        values = [t.strip(",") for t in tokens if t.strip(",")]
        if len(values) != 4:
            raise ValueError(
                f"Expected 4 coordinates (restaurant x y, customer x y), "
                f"got {len(values)}."
            )
        result: list[int] = []
        for text in values:
            try:
                number = int(text)
            except ValueError:
                raise ValueError(f"'{text}' is not an integer.") from None
            if not 0 <= number <= MAX_INPUT_COORDINATE:
                raise ValueError(
                    f"Coordinate {number} is out of range "
                    f"(0-{MAX_INPUT_COORDINATE})."
                )
            result.append(number)
        return result

    def read_order_coordinates(
        self, args: list[str], reader: Callable[[str], str]
    ) -> tuple[list[int], list[int]]:
        """Obtain restaurant and customer coordinates.

        Uses inline arguments when four are supplied, otherwise prompts the
        user through ``reader``.

        Args:
            args: Arguments following the ``start`` command.
            reader: Callable that displays a prompt and returns user input.

        Returns:
            ``(restaurant_pos, customer_pos)`` as lists of two integers.
        """
        tokens = args
        if len([t for t in tokens if t.strip(",")]) < 4:
            text = reader(
                "Enter restaurant x, restaurant y, customer x, customer y: "
            )
            tokens = text.split()
        coords = self.parse_coordinates(tokens)
        return coords[:2], coords[2:]
