"""Command parsing, aliases, command history and input validation."""

import logging
import re
from typing import Callable, List, Optional, Sequence, Tuple, Union

from grid_map import validate_coordinate

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 200

COMMAND_ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "st": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "t": "tick",
    "save": "save",
    "history": "history",
    "h?": "history",
    "help": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Commands entered so far (most recent last).
    """

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            input_func: Function used to read a line (injectable for tests).
        """
        self._input = input_func
        self.command_history: List[str] = []
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable line editing and up/down history when readline is available."""
        try:
            import readline  # noqa: F401  (imported for its side effects)
        except ImportError:
            logger.debug("readline not available; history navigation disabled")

    def read_line(self, prompt: str) -> str:
        """Read one raw line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.
        """
        return self._input(prompt).strip()

    def read_command(self, prompt: str = "dispatch> ") -> str:
        """Read a command line and record it in the history.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped command line (may be empty).
        """
        line = self.read_line(prompt)
        if line:
            self.command_history.append(line)
            if len(self.command_history) > HISTORY_LIMIT:
                del self.command_history[: len(self.command_history) - HISTORY_LIMIT]
        return line

    @staticmethod
    def split_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into the command name and arguments.

        Args:
            line: Raw command line.

        Returns:
            ``(name, args)`` where name is lower-cased.
        """
        parts = line.split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def resolve_command(name: str) -> Optional[str]:
        """Map a command name or shortcut to its canonical command.

        Args:
            name: Command name or alias.

        Returns:
            Canonical command name, or None if unknown.
        """
        return COMMAND_ALIASES.get(name.lower())

    @staticmethod
    def parse_coordinates(source: Union[str, Sequence[str]]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts whitespace- or comma-separated text, or a sequence of tokens.

        Args:
            source: Text or tokens ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range of a value is invalid.
        """
        if isinstance(source, str):
            tokens = [tok for tok in re.split(r"[\s,]+", source.strip()) if tok]
        else:
            tokens = [str(tok) for tok in source]
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integer coordinates, got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            values.append(validate_coordinate(value))
        return values
