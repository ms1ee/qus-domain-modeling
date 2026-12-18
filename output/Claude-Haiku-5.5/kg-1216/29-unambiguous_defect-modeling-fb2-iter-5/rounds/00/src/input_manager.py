"""Command parsing, shortcut resolution, history and input validation."""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from path_planner import COORD_MAX, COORD_MIN

logger = logging.getLogger("dispatch.input")

ALIASES = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
    "hist": "history",
}


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Commands entered so far, in order.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read a raw line from standard input.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The line without surrounding whitespace.

        Raises:
            EOFError: If input is closed.
            KeyboardInterrupt: If the user interrupts input.
        """
        return input(prompt).strip()

    def expand(self, line: str) -> str:
        """Expand history shortcuts (``!!``, ``!N``) and record the command.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line (possibly empty).

        Raises:
            ValueError: If a history reference cannot be resolved.
        """
        line = line.strip()
        if line == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"history entry {index} does not exist")
            line = self.command_history[index - 1]
        if line:
            self.command_history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a resolved command name and arguments.

        Args:
            line: Expanded command line.

        Returns:
            Tuple ``(command, args)`` with the command lowercased and
            shortcuts resolved.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        return ALIASES.get(command, command), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Four tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            The coordinates as a list of ints.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integer coordinates: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates.

        Returns:
            Validated coordinates.

        Raises:
            ValueError: If the entered values are invalid.
        """
        print(
            f"Enter restaurant_x restaurant_y customer_x customer_y "
            f"({COORD_MIN}-{COORD_MAX}):"
        )
        return self.parse_coordinates(self.read_line("coords> ").split())

    def history_text(self) -> str:
        """Return the command history as a numbered list."""
        if not self.command_history:
            return "History is empty."
        return "\n".join(
            f"{index:>3}  {command}"
            for index, command in enumerate(self.command_history, start=1)
        )

    @staticmethod
    def help_text() -> str:
        """Return the list of available commands."""
        return (
            "Commands:\n"
            "  start [rx ry cx cy]  (n) create an order and dispatch a rider\n"
            "  status               (s) funds and rider snapshot\n"
            "  orders               (o) order details\n"
            "  riders               (r) rider status-change log\n"
            "  map                  (m) ASCII map of riders and orders\n"
            "  tick [n]             (t) advance time by n ticks (default 1)\n"
            "  history              (hist) list entered commands\n"
            "  !! / !N              repeat last / N-th command\n"
            "  help                 (h, ?) show this list\n"
            "  quit | exit          (q, e) leave the program"
        )
