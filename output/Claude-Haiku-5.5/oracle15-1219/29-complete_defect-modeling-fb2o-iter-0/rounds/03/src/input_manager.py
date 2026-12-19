"""Command parsing, shortcut resolution, validation and command history."""

import logging

from config import CONFIG

logger = logging.getLogger(__name__)

COMMANDS = (
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "history",
    "help",
    "quit",
    "exit",
)

COMMAND_ALIASES = {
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

COORDINATE_LABELS = (
    "restaurant_x",
    "restaurant_y",
    "customer_x",
    "customer_y",
)


class ValidationError(ValueError):
    """Raised when user input is malformed or out of range."""


class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name.
        arguments: List of integer arguments.
    """

    def __init__(self, name, arguments=None):
        """Create a command with its name and integer arguments."""
        self.name = name
        self.arguments = list(arguments or [])

    def __repr__(self):
        return f"Command(name={self.name!r}, arguments={self.arguments!r})"


class InputManager:
    """Reads, resolves and parses command-line input.

    Attributes:
        command_history: Accepted raw command lines in order.
    """

    def __init__(self):
        """Create an empty command history."""
        self.command_history = []

    def read_line(self, prompt="> "):
        """Read one line, resolving '!!' and '!n' history shortcuts.

        Returns:
            The command text (possibly empty).

        Raises:
            ValidationError: If a history shortcut cannot be resolved.
        """
        raw = input(prompt).strip()
        resolved = self.resolve_shortcut(raw)
        if resolved:
            self.command_history.append(resolved)
        return resolved

    def resolve_shortcut(self, line):
        """Expand '!!' and '!n' into previously entered commands."""
        if line == "!!":
            if not self.command_history:
                raise ValidationError("No previous command to repeat.")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValidationError(
                    f"No command #{index} in history "
                    f"(have {len(self.command_history)})."
                )
            return self.command_history[index - 1]
        return line

    @staticmethod
    def parse_int(text, label, low, high):
        """Parse an integer within [low, high].

        Raises:
            ValidationError: If ``text`` is not an integer or is out of range.
        """
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise ValidationError(
                f"{label} must be an integer, got '{text}'."
            )
        if not low <= value <= high:
            raise ValidationError(
                f"{label} must be between {low} and {high}, got {value}."
            )
        return value

    def parse_coordinates(self, tokens):
        """Validate exactly four map coordinates.

        Returns:
            List of four integers.
        """
        if len(tokens) != 4:
            raise ValidationError(
                "start needs four integer coordinates: "
                "restaurant_x restaurant_y customer_x customer_y."
            )
        map_size = int(CONFIG["map_size"])
        return [
            self.parse_int(token, COORDINATE_LABELS[index], 0, map_size)
            for index, token in enumerate(tokens)
        ]

    def prompt_coordinates(self, input_func=input):
        """Interactively ask for the four coordinates, re-prompting on error.

        Returns:
            List of four integers.
        """
        map_size = int(CONFIG["map_size"])
        values = []
        for label in COORDINATE_LABELS:
            while True:
                raw = input_func(f"{label} (0-{map_size}): ").strip()
                try:
                    values.append(self.parse_int(raw, label, 0, map_size))
                    break
                except ValidationError as exc:
                    print(f"Error: {exc}")
        return values

    def parse(self, line):
        """Parse a command line into a :class:`Command`.

        Raises:
            ValidationError: For unknown commands or invalid arguments.
        """
        tokens = line.split()
        if not tokens:
            raise ValidationError("Empty command. Type 'help' for commands.")
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValidationError(
                f"Unknown command '{tokens[0]}'. Type 'help' for commands."
            )
        args = tokens[1:]
        if name == "start":
            arguments = self.parse_coordinates(args) if args else []
        elif name == "tick":
            if args:
                if len(args) != 1:
                    raise ValidationError("tick takes at most one argument.")
                arguments = [self.parse_int(args[0], "tick count", 1, 10000)]
            else:
                arguments = [1]
        elif args:
            raise ValidationError(f"'{name}' takes no arguments.")
        else:
            arguments = []
        return Command(name, arguments)
