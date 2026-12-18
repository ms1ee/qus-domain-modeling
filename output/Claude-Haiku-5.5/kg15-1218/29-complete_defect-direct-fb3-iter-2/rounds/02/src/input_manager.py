"""Command parsing, shortcut handling, history and input validation."""

import logging
from typing import Callable, List, Optional, Sequence, Tuple

from order_model import MAP_SIZE

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "tick": "tick", "t": "tick",
    "map": "map", "m": "map",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "save": "save", "load": "load",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_NAMES = ("restaurant x", "restaurant y", "customer x", "customer y")

HELP_TEXT = """Commands (shortcut in brackets):
  start  [s]            Enter restaurant and customer coordinates (x y x y, 0-800)
  status [st]           Show funds, riders and their states
  orders [o]            Show all orders with times and assigned riders
  riders [r]            Show every rider status change log entry
  tick [t] [n]          Advance the simulation by n ticks (default 1)
  map    [m]            Show the ASCII map with riders and orders
  history [hist]        Show command history
  save [path]           Save riders, orders and config to JSON
  load [path]           Load system parameters from a JSON config file
  help   [h, ?]         Show this help
  quit   [q, exit]      Exit the program
  !!                    Repeat the previous command
"""


class InputError(ValueError):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Reads, parses and validates user commands.

    Attributes:
        history: Chronological list of entered commands.
    """

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print messages (defaults to ``print``).
        """
        self._reader = reader
        self._writer = writer
        self.history: List[str] = []
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable line editing and arrow-key history when readline exists."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read one command line.

        ``!!`` is replaced with the previous command. Non-empty commands are
        appended to the history.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped command line (may be empty).

        Raises:
            InputError: If ``!!`` is used with an empty history.
            EOFError: If input is closed.
        """
        line = self._reader(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("no previous command to repeat")
            line = self.history[-1]
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            InputError: If the command is empty or unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("empty command")
        name = tokens[0].lower()
        canonical = COMMAND_ALIASES.get(name)
        if canonical is None:
            raise InputError(f"unknown command '{name}'. Type 'help' for the list.")
        return canonical, tokens[1:]

    @staticmethod
    def parse_int(text: str, name: str, low: int, high: int) -> int:
        """Parse and range-check an integer.

        Args:
            text: Text to parse.
            name: Human-readable name used in error messages.
            low: Inclusive minimum.
            high: Inclusive maximum.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the text is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise InputError(f"{name} must be an integer, got '{text}'") from None
        if not low <= value <= high:
            raise InputError(f"{name} must be between {low} and {high}, got {value}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four integers in range 0-800.

        Raises:
            InputError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise InputError(f"expected 4 integers, got {len(tokens)}")
        return [cls.parse_int(tok, name, 0, MAP_SIZE)
                for tok, name in zip(tokens, COORDINATE_NAMES)]

    def read_order_coordinates(self, prompt: Optional[str] = None) -> Optional[List[int]]:
        """Prompt until four valid coordinates are entered or input is cancelled.

        Args:
            prompt: Optional prompt override.

        Returns:
            The four integers, or ``None`` if the user cancelled with an
            empty line.
        """
        prompt = prompt or (f"Enter restaurant_x restaurant_y customer_x customer_y "
                            f"(0-{MAP_SIZE}, empty to cancel): ")
        while True:
            line = self._reader(prompt).strip()
            if not line:
                return None
            tokens = line.replace(",", " ").split()
            try:
                return self.parse_coordinates(tokens)
            except InputError as exc:
                self._writer(f"Invalid input: {exc}. Try again or press Enter to cancel.")
