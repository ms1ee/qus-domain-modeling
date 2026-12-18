"""Command parsing, shortcut resolution, and input validation."""

from typing import List, Tuple

from path_planner import MAP_SIZE


class InputError(ValueError):
    """Raised for invalid user input; the message is shown to the user."""


class InputManager:
    """Reads, parses, and validates user commands.

    Attributes:
        history: Chronological list of accepted command lines.
    """

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick",
        "save", "history", "help", "quit", "exit",
    )
    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "history",
        "?": "help",
        "q": "quit",
    }

    def __init__(self, history_limit: int = 200) -> None:
        """Create the input manager.

        Args:
            history_limit: Maximum number of command lines kept in history.
        """
        self.history: List[str] = []
        self._history_limit = history_limit

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input and record it in history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line (may be empty).
        """
        line = input(prompt).strip()
        if line:
            self.history.append(line)
            if len(self.history) > self._history_limit:
                del self.history[0]
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command_name, args)``.

        Raises:
            InputError: If the command is unknown.
        """
        tokens = line.split()
        if not tokens:
            raise InputError("Empty command. Type 'help' for a list of commands.")
        raw = tokens[0].lower()
        name = self.SHORTCUTS.get(raw, raw)
        if name not in self.COMMANDS:
            raise InputError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Four string tokens.

        Returns:
            List of four integers within 0-800.

        Raises:
            InputError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"Coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[int]:
        """Prompt the user for four coordinates and validate them.

        Returns:
            List of four validated integers.

        Raises:
            InputError: If the entered values are invalid.
        """
        line = self.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
        )
        return self.parse_coordinates(line.replace(",", " ").split())
