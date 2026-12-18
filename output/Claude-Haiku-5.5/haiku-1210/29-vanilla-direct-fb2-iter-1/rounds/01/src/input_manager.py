"""Command parsing, input validation and command history."""

from __future__ import annotations

from typing import Any, Callable, Optional

from constants import MAP_SIZE

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses commands, validates coordinates and records history.

    Attributes:
        history: Previously executed command lines, oldest first.
        max_history: Maximum number of history entries retained.
    """

    ALIASES: dict[str, str] = {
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
        "check": "check",
        "c": "check",
        "save": "save",
        "history": "history",
        "help": "help",
        "h": "help",
        "?": "help",
        "quit": "quit",
        "exit": "quit",
        "q": "quit",
    }

    COORDINATE_LABELS: tuple[str, ...] = (
        "restaurant x",
        "restaurant y",
        "customer x",
        "customer y",
    )

    def __init__(
        self,
        reader: Optional[Callable[[str], str]] = None,
        max_history: int = 200,
    ) -> None:
        """Create an input manager.

        Args:
            reader: Function used to read a line (defaults to ``input``).
            max_history: Maximum number of history entries to keep.
        """
        self._reader: Callable[[str], str] = reader or input
        self.history: list[str] = []
        self.max_history = max_history

    def read_line(self, prompt: str) -> str:
        """Read one stripped line from the user.

        Args:
            prompt: Prompt text.

        Returns:
            The entered text without surrounding whitespace.

        Raises:
            EOFError: If the input stream is closed.
        """
        return self._reader(prompt).strip()

    def expand_shortcut(self, line: str) -> str:
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line: Raw command line.

        Returns:
            The expanded command line, or the original line.

        Raises:
            InputError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise InputError("no command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        return line

    def record(self, line: str) -> None:
        """Append a command line to the history.

        Args:
            line: Executed command line.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.max_history:
            del self.history[: len(self.history) - self.max_history]

    def parse(self, line: str) -> tuple[Optional[str], list[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Command line text.

        Returns:
            Tuple ``(command, args)``. ``command`` is None for unknown
            commands, in which case ``args[0]`` holds the raw word.
        """
        parts = line.split()
        if not parts:
            return "", []
        command = self.ALIASES.get(parts[0].lower())
        if command is None:
            return None, parts
        return command, parts[1:]

    @staticmethod
    def parse_int(
        token: Any,
        label: str,
        low: Optional[int] = None,
        high: Optional[int] = None,
    ) -> int:
        """Parse an integer token and check its range.

        Args:
            token: Text to parse.
            label: Name used in error messages.
            low: Optional inclusive lower bound.
            high: Optional inclusive upper bound.

        Returns:
            The parsed integer.

        Raises:
            InputError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise InputError(f"{label} must be an integer, got '{token}'") from None
        if (low is not None and value < low) or (high is not None and value > high):
            raise InputError(
                f"{label} must be between {low} and {high}, got {value}"
            )
        return value

    @classmethod
    def parse_coordinates(cls, tokens: list[str]) -> list[int]:
        """Parse exactly four map coordinates.

        Args:
            tokens: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            The four validated integers.

        Raises:
            InputError: If the count or any value is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                "expected 4 coordinates: restaurant_x restaurant_y "
                f"customer_x customer_y, got {len(tokens)}"
            )
        return [
            cls.parse_int(token, label, 0, MAP_SIZE)
            for token, label in zip(tokens, cls.COORDINATE_LABELS)
        ]

    def prompt_coordinates(self) -> list[int]:
        """Interactively ask for the four coordinates, re-prompting on errors.

        Returns:
            The four validated integers.

        Raises:
            EOFError: If the input stream is closed.
        """
        values: list[int] = []
        for label in self.COORDINATE_LABELS:
            while True:
                raw = self._reader(f"  {label} (0-{MAP_SIZE}): ").strip()
                try:
                    values.append(self.parse_int(raw, label, 0, MAP_SIZE))
                    break
                except InputError as exc:
                    print(f"Error: {exc}. Please try again.")
        return values
