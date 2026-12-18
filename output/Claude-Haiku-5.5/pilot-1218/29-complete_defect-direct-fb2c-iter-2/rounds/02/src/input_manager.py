"""Command parsing, shortcut keys, command history and input validation."""

import logging
from typing import Callable, List, Optional, Tuple

import system

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "hi": "history",
    "h": "help",
    "?": "help",
    "sv": "save",
    "q": "quit",
    "e": "exit",
}

COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer, 0-800).
                       Prompts for the four values if none are given.
  status (st)          Show system funds, riders and their orders.
  orders (o)           Show details of all orders.
  riders (r)           Show the status-change log of every rider.
  map (m)              Show the ASCII city map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history (hi)         Show command history.
  !!  /  !n            Repeat the last command / the n-th command.
  save [path] (sv)     Save state to a JSON file.
  help (h, ?)          Show this help.
  quit (q) / exit (e)  Leave the program.
Every command is followed by one simulation tick."""


class InputManager:
    """Read, parse and validate user commands."""

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (``input`` by default).
            writer: Function used to print messages (``print`` by default).
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []

    def read_command(self) -> Optional[str]:
        """Read one command line and resolve history shortcuts.

        Returns:
            The command text, an empty string, or ``None`` on end of input.
        """
        try:
            raw = self._reader("food> ").strip()
        except EOFError:
            return None
        if raw == "!!":
            if not self.history:
                self._writer("No previous command.")
                return ""
            raw = self.history[-1]
            self._writer(f"Repeating: {raw}")
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No command #{index} in history.")
            raw = self.history[index - 1]
            self._writer(f"Repeating: {raw}")
        if raw:
            self.history.append(raw)
        return raw

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a command line into the command name and its arguments."""
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_integer(token: str, label: str) -> int:
        """Convert ``token`` to an integer.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(
                f"{label} must be an integer, got '{token}'.") from None

    @staticmethod
    def validate_coordinate(value: int, label: str) -> int:
        """Check that a coordinate lies within 0-800.

        Raises:
            ValueError: If the value is out of range.
        """
        if not 0 <= value <= system.MAP_SIZE:
            raise ValueError(
                f"{label} must be between 0 and {system.MAP_SIZE}, got {value}.")
        return value

    def prompt_for_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates.

        Invalid entries are reported and the same prompt is repeated.
        """
        values: List[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self._reader(f"  {label} (0-{system.MAP_SIZE}): ")
                try:
                    value = self.parse_integer(raw.strip(), label)
                    values.append(self.validate_coordinate(value, label))
                    break
                except ValueError as exc:
                    self._writer(f"Invalid input: {exc}")
        return values

    def parse_order_coordinates(self, tokens: List[str]) -> List[int]:
        """Return the four validated order coordinates.

        Args:
            tokens: Arguments following the ``start`` command. If empty,
                the values are requested interactively.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong argument count, non-integer or out-of-range
                values.
        """
        if not tokens:
            return self.prompt_for_coordinates()
        if len(tokens) != 4:
            raise ValueError(
                "'start' needs exactly 4 integers: restaurant x y, "
                f"customer x y (got {len(tokens)}).")
        return [self.validate_coordinate(self.parse_integer(tok, label), label)
                for tok, label in zip(tokens, COORD_LABELS)]
