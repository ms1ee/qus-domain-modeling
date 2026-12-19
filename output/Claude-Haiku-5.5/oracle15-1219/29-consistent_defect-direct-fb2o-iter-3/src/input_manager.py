"""Command parsing, shortcut keys, command history and input validation."""

import logging
import re
from typing import Callable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 1000

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "t": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "save": "save",
    "load": "load",
    "help": "help", "h": "help", "?": "help",
    "history": "history",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads, validates and records user commands."""

    def __init__(self, input_func: Callable[[str], str] = input):
        """Create the input manager.

        Args:
            input_func: Function used to read a line (injectable for testing).
        """
        self._input_func = input_func
        self._history: List[str] = []

    @property
    def history(self) -> List[str]:
        """Return a copy of the command history."""
        return list(self._history)

    def read_line(self, prompt: str = "> ") -> str:
        """Read one raw line of input.

        Args:
            prompt: Prompt text.

        Returns:
            The raw input line.
        """
        return self._input_func(prompt)

    def read_command(self) -> Tuple[Optional[str], List[str]]:
        """Read and parse one command line.

        ``!!`` repeats the previous command. Empty input yields ``(None, [])``.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            ValueError: If the command is unknown or there is nothing to repeat.
        """
        raw = self.read_line().strip()
        if not raw:
            return None, []
        if raw == "!!":
            if not self._history:
                raise ValueError("no previous command to repeat")
            raw = self._history[-1]
            print(f"Repeating: {raw}")
        self._history.append(raw)
        return self.parse_command(raw)

    def parse_command(self, raw: str) -> Tuple[str, List[str]]:
        """Split a raw command line into a canonical command and arguments.

        Args:
            raw: Raw command text.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            ValueError: If the command is not recognised.
        """
        parts = raw.split()
        name = parts[0].lower()
        if name not in COMMAND_ALIASES:
            raise ValueError(f"unknown command '{parts[0]}'. Type 'help' for the list of commands.")
        return COMMAND_ALIASES[name], parts[1:]

    @staticmethod
    def parse_coordinates(text: str) -> List[int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Input text such as ``"100 200 300 400"``.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
        if len(tokens) != 4:
            raise ValueError(
                "expected four integer coordinates: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"coordinate {value} is out of range ({MIN_COORD}-{MAX_COORD})"
                )
            values.append(value)
        return values

    def read_order(self) -> List[int]:
        """Prompt until four valid coordinates are entered.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            EOFError: If input is closed.
        """
        prompt = "Enter restaurant x y and customer x y: "
        while True:
            text = self.read_line(prompt)
            try:
                return self.parse_coordinates(text)
            except ValueError as exc:
                print(f"Invalid input: {exc}")

    def show_history(self) -> str:
        """Return the numbered command history as text."""
        if not self._history:
            return "History is empty."
        return "\n".join(f"{i:>3}: {cmd}" for i, cmd in enumerate(self._history, start=1))
