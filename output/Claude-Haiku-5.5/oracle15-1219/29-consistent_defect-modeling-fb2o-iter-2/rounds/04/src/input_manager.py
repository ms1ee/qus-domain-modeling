"""Command parsing, shortcut handling, history, and input validation."""

from typing import List, Optional

import config

try:  # Enables line editing and history recall where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

COMMAND_ALIASES = {
    "start": "start",
    "1": "start",
    "status": "status",
    "2": "status",
    "orders": "orders",
    "3": "orders",
    "riders": "riders",
    "4": "riders",
    "map": "map",
    "m": "map",
    "5": "map",
    "help": "help",
    "h": "help",
    "?": "help",
    "history": "history",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start    [1]  Enter restaurant and customer coordinates and dispatch an order
  status   [2]  Show system funds, riders and their orders
  orders   [3]  Show all orders
  riders   [4]  Show every recorded rider status change
  map      [5]  Show the ASCII map
  history       Show recent commands
  help     [h]  Show this help
  quit     [q]  Exit (also: exit)
  !!            Repeat the previous command"""


def parse_coordinates(text: str) -> List[int]:
    """Parse and validate four integer coordinates.

    Args:
        text: User input such as ``"100 200 700 300"`` or ``"100,200,700,300"``.

    Returns:
        ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Raises:
        ValueError: If the format is wrong, a value is not an integer, or a
            value is outside the accepted range.
    """
    parts = text.replace(",", " ").split()
    if len(parts) != 4:
        raise ValueError(
            "Please enter exactly four integers: "
            "restaurant_x restaurant_y customer_x customer_y."
        )
    try:
        values = [int(part) for part in parts]
    except ValueError:
        raise ValueError("All coordinates must be integers.") from None
    for value in values:
        if not config.COORD_INPUT_MIN <= value <= config.COORD_INPUT_MAX:
            raise ValueError(
                f"Coordinate {value} is out of range "
                f"{config.COORD_INPUT_MIN}-{config.COORD_INPUT_MAX}."
            )
    return values


class InputManager:
    """Reads and interprets user commands.

    Attributes:
        command_history: Previously entered commands, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read a raw line of input; EOF is reported as ``"quit"``."""
        try:
            return input(prompt)
        except EOFError:
            return "quit"

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read a command, resolving ``!!`` and recording it in history.

        Args:
            prompt: Text displayed before reading.

        Returns:
            The stripped command text (may be empty).
        """
        raw = self.read_line(prompt).strip()
        if raw == "!!":
            if not self.command_history:
                return ""
            raw = self.command_history[-1]
        if raw:
            self.command_history.append(raw)
            if len(self.command_history) > config.HISTORY_LIMIT:
                del self.command_history[: len(self.command_history) - config.HISTORY_LIMIT]
        return raw

    @staticmethod
    def parse_command(text: str) -> Optional[str]:
        """Map a command or shortcut to its canonical name, or None if unknown."""
        return COMMAND_ALIASES.get(text.strip().lower())

    def prompt_order_coordinates(self) -> List[int]:
        """Ask for and validate the four order coordinates.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the input is invalid.
        """
        text = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y "
            f"({config.COORD_INPUT_MIN}-{config.COORD_INPUT_MAX}): "
        )
        return parse_coordinates(text)

    def history_text(self) -> str:
        """Return the recent command history as a numbered list."""
        if not self.command_history:
            return "No commands yet."
        return "\n".join(
            f"{index:>3}: {command}"
            for index, command in enumerate(self.command_history[-20:], start=1)
        )
