"""Command parsing, shortcut resolution, history and input validation."""

from typing import List, Optional

from order_model import MAP_SIZE


class InputError(Exception):
    """Raised for invalid user input; the message is shown to the user."""


class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (for example "start").
        arguments: Remaining tokens as strings.
    """

    def __init__(self, name: str, arguments: List[str]) -> None:
        """Create a command.

        Args:
            name: Canonical command name.
            arguments: Argument tokens.
        """
        self.name = name
        self.arguments = arguments

    def __repr__(self) -> str:
        return f"Command({self.name!r}, {self.arguments!r})"


class InputManager:
    """Parses raw input lines into commands and validates coordinates.

    Attributes:
        command_history: Every accepted command line, oldest first.
    """

    ALIASES = {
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
        "e": "exit",
        "x": "exit",
    }

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.command_history: List[str] = []

    def parse(self, line: str) -> Optional[Command]:
        """Parse one input line.

        Supports shortcut aliases, "!!" (repeat last command) and "!N"
        (repeat history entry N, 1-based).

        Args:
            line: Raw text entered by the user.

        Returns:
            A Command, or None for a blank line.

        Raises:
            InputError: If a history reference cannot be resolved.
        """
        text = line.strip()
        if not text:
            return None
        if text.startswith("!"):
            text = self._expand_history(text)
        tokens = text.split()
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        self.command_history.append(text)
        return Command(name, tokens[1:])

    def _expand_history(self, text: str) -> str:
        """Resolve "!!" or "!N" to an earlier command line."""
        if not self.command_history:
            raise InputError("No commands in history yet.")
        if text == "!!":
            return self.command_history[-1]
        if text[1:].isdigit():
            index = int(text[1:]) - 1
            if 0 <= index < len(self.command_history):
                return self.command_history[index]
            raise InputError(f"History entry {text[1:]} does not exist.")
        raise InputError(f"Unknown history reference '{text}'.")

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Strings for restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            The four values as integers.

        Raises:
            InputError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected four integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values: List[int] = []
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        for label, token in zip(labels, tokens):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"The {label} value '{token}' is not an integer.")
            if not 0 <= value <= MAP_SIZE:
                raise InputError(
                    f"The {label} value {value} is outside the range 0-{MAP_SIZE}."
                )
            values.append(value)
        return values
