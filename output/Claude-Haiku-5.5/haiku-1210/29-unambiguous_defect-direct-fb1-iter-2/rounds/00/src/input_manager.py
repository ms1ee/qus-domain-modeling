"""Command parsing, input validation, aliases and command history."""

import logging
import re
from typing import List, Optional, Tuple

from globalvar import MAP_SIZE

logger = logging.getLogger(__name__)

try:  # readline gives arrow-key editing and history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None


class InputManager:
    """Reads, validates and parses user commands.

    Attributes:
        history: Executed command lines in order.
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
        "sv": "save",
        "ld": "load",
        "q": "quit",
        "e": "exit",
    }

    def __init__(self) -> None:
        """Create the input manager with an empty command history."""
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one stripped line from standard input.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.

        Raises:
            EOFError: If input is closed.
            KeyboardInterrupt: If the user interrupts input.
        """
        return input(prompt).strip()

    def expand_history(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw input line.

        Returns:
            The expanded command line.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("No previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:]) - 1
            if not 0 <= index < len(self.history):
                raise ValueError(f"No history entry {line[1:]}")
            return self.history[index]
        return line

    def record(self, line: str) -> None:
        """Append an executed command to the history.

        Args:
            line: The command line to record.
        """
        self.history.append(line)

    def parse(self, line: str) -> Tuple[str, str]:
        """Split a command line into a command name and argument text.

        Aliases such as ``s`` or ``q`` are resolved to full command names.

        Args:
            line: Command line.

        Returns:
            A tuple ``(command, arguments)``.
        """
        parts = line.strip().split(maxsplit=1)
        if not parts:
            return "", ""
        command = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        return self.ALIASES.get(command, command), args

    @staticmethod
    def parse_coordinates(text: str) -> List[int]:
        """Parse four integer coordinates from user text.

        Accepts whitespace or comma separators.

        Args:
            text: Text such as ``"100 200 300 400"``.

        Returns:
            A list of four integers in the range 0-800.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def parse_tick_count(args: str, default: int = 1) -> int:
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            args: Argument text, possibly empty.
            default: Value used when no argument is given.

        Returns:
            A positive integer no larger than 1000.

        Raises:
            ValueError: If the argument is not a valid count.
        """
        text = args.strip()
        if not text:
            return default
        if not text.isdigit():
            raise ValueError("Tick count must be a positive integer")
        count = int(text)
        if not 1 <= count <= 1000:
            raise ValueError("Tick count must be between 1 and 1000")
        return count

    @staticmethod
    def parse_optional_path(args: str) -> Optional[str]:
        """Return the optional file path argument, or None when empty.

        Args:
            args: Argument text.

        Returns:
            The stripped path or None.
        """
        text = args.strip()
        return text or None
