"""Command parsing, shortcut resolution, history and coordinate validation."""

import re
from typing import Callable, List, Optional, Tuple

from config import MAP_SIZE

SPLIT_PATTERN = re.compile(r"[\s,]+")

COMMANDS = {
    "start", "status", "orders", "riders", "map", "tick",
    "save", "load", "history", "help", "quit", "exit",
}

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "tick",
    "w": "save",
    "l": "load",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Parses user input lines and keeps command history.

    Attributes:
        history: Executed command lines, oldest first.
    """

    def __init__(self) -> None:
        self.history: List[str] = []

    @staticmethod
    def resolve_command(token: str) -> str:
        """Map a command word or shortcut key to its full command name.

        Args:
            token: Command word or single-key shortcut.

        Returns:
            str: Canonical command name.

        Raises:
            InputError: If the token is unknown.
        """
        word = token.lower()
        if word in COMMANDS:
            return word
        if word in SHORTCUTS:
            return SHORTCUTS[word]
        raise InputError(f"unknown command '{token}'. Type 'help' for the command list.")

    def parse_line(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Parse one input line into a command and its arguments.

        Supports ``!!`` (repeat last command) and ``!n`` (re-run history item n).

        Args:
            line: Raw line typed by the user.

        Returns:
            tuple: ``(command, args)``; command is None for blank input.

        Raises:
            InputError: On invalid history references or unknown commands.
        """
        text = line.strip()
        if not text:
            return None, []
        if text.startswith("!"):
            if text == "!!":
                if not self.history:
                    raise InputError("no previous command to repeat")
                text = self.history[-1]
            else:
                try:
                    index = int(text[1:]) - 1
                except ValueError as exc:
                    raise InputError("use !! or !<number> to repeat history") from exc
                if not 0 <= index < len(self.history):
                    raise InputError(f"history item {index + 1} does not exist")
                text = self.history[index]
        tokens = [t for t in SPLIT_PATTERN.split(text) if t]
        command = self.resolve_command(tokens[0])
        args = tokens[1:]
        self.history.append(text)
        return command, args

    @staticmethod
    def parse_coordinates(tokens) -> Tuple[int, int, int, int]:
        """Parse and validate the four order coordinates.

        Accepts whitespace- or comma-separated integers.

        Args:
            tokens: Iterable of strings containing the coordinates.

        Returns:
            tuple: ``(restaurant_x, restaurant_y, customer_x, customer_y)``.

        Raises:
            InputError: If the count, type or range is invalid.
        """
        values = []
        for token in tokens:
            for part in SPLIT_PATTERN.split(str(token)):
                if not part:
                    continue
                try:
                    values.append(int(part))
                except ValueError as exc:
                    raise InputError(f"'{part}' is not an integer") from exc
        if len(values) != 4:
            raise InputError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(values)}")
        for value in values:
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
        return (values[0], values[1], values[2], values[3])

    def prompt_coordinates(self, read: Callable[[str], str],
                           write: Callable[[str], None]) -> Optional[Tuple[int, int, int, int]]:
        """Interactively ask for the four coordinates, re-prompting on errors.

        Args:
            read: Function used to read a line (e.g. ``input``).
            write: Function used to print messages (e.g. ``print``).

        Returns:
            tuple | None: Validated coordinates, or None if the user cancelled.
        """
        labels = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]
        values: List[int] = []
        for label in labels:
            while True:
                text = read(f"{label} (0-{MAP_SIZE}, 'cancel' to abort): ").strip()
                if text.lower() == "cancel":
                    return None
                try:
                    values.append(self.parse_coordinates([text])[0])
                    break
                except InputError as exc:
                    if "expected 4" in str(exc):
                        write("Please enter a single integer value.")
                    else:
                        write(f"Invalid input: {exc}. Try again.")
        return (values[0], values[1], values[2], values[3])
