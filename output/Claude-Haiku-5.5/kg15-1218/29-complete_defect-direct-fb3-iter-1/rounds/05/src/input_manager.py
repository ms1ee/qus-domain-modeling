"""Command parsing, shortcut expansion, command history and input validation."""

from __future__ import annotations

import globalvar

MIN_COORD = 0
MAX_COORD = 800
HISTORY_LIMIT = 200

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "history",
    "?": "help",
    "q": "quit",
    "e": "exit",
}

COORD_LABELS = ["Restaurant x", "Restaurant y", "Customer x", "Customer y"]


class InputManager:
    """Handles reading, expanding and validating user commands."""

    def __init__(self) -> None:
        """Ensure the command history list exists in the global store."""
        if globalvar.get_value("command_history") is None:
            globalvar.set_value("command_history", [])

    @property
    def history(self) -> list[str]:
        """Previously entered commands, oldest first."""
        return globalvar.get_value("command_history", [])

    @staticmethod
    def read_line(prompt: str) -> str:
        """Read one line of user input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: If input is closed.
        """
        return input(prompt).strip()

    def expand(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The line to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("No previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry #{index}")
            return self.history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Append a command to the history, trimming to the history limit.

        Args:
            line: Command line to record.
        """
        history = self.history
        history.append(line)
        if len(history) > HISTORY_LIMIT:
            del history[: len(history) - HISTORY_LIMIT]

    @staticmethod
    def parse_command(line: str) -> tuple[str, list[str]]:
        """Split a command line into a command name and arguments.

        Args:
            line: Input line.

        Returns:
            Tuple ``(command, args)`` with the command lower-cased and aliases
            resolved. The command is an empty string for blank lines.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinate(token: str, label: str) -> int:
        """Parse and validate one coordinate token.

        Args:
            token: Text entered by the user.
            label: Name of the coordinate for error messages.

        Returns:
            The integer coordinate.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be an integer, got '{token}'") from exc
        if not MIN_COORD <= value <= MAX_COORD:
            raise ValueError(f"{label} must be within {MIN_COORD}-{MAX_COORD}, got {value}")
        return value

    @classmethod
    def parse_coordinates(cls, tokens: list[str]) -> list[int]:
        """Parse four coordinate tokens ``rx ry cx cy``.

        Args:
            tokens: Four text tokens.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        return [cls.parse_coordinate(t, label) for t, label in zip(tokens, COORD_LABELS)]
