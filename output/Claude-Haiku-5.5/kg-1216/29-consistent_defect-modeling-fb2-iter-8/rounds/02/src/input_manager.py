"""Command parsing, coordinate validation and command history."""

from typing import List, Optional, Tuple

COORD_MIN = 0
COORD_MAX = 1000
COMMANDS = ("start", "status", "orders", "riders", "map", "tick",
            "history", "help", "quit", "exit")


class InputManager:
    """Parses raw command lines and keeps the command history."""

    def __init__(self) -> None:
        self.command_history: List[str] = []

    def parse(self, line: str) -> Optional[Tuple[str, List[str]]]:
        """Parse one input line into (command, arguments).

        Supports the shortcut '!!' to repeat the last command and 'q'
        as an alias for 'quit'.

        Returns:
            (command, args) or None for a blank line.

        Raises:
            ValueError: For '!!' with empty history, or unknown commands.
        """
        text = line.strip()
        if not text:
            return None
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]
        self.command_history.append(text)
        parts = text.split()
        cmd = parts[0].lower()
        if cmd == "q":
            cmd = "quit"
        if cmd not in COMMANDS:
            raise ValueError(f"unknown command '{parts[0]}'. Type 'help'.")
        return cmd, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-1000.

        Args:
            tokens: Four string tokens [rx, ry, cx, cy].

        Returns:
            List of four ints.

        Raises:
            ValueError: With a clear message on wrong count, type or range.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        labels = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        for label, token in zip(labels, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"{label}={value} is outside {COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values
