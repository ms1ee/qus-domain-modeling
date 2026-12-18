"""Command parsing, shortcut resolution, history and input validation."""

from typing import Callable, List, Optional, Sequence, Tuple

import config

try:  # Enables arrow-key command history where available.
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - platform dependent
    pass

COMMANDS = (
    "start", "status", "orders", "riders", "map", "tick",
    "save", "help", "history", "quit", "exit",
)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Reads, validates and parses user commands."""

    def __init__(self, reader: Optional[Callable[[str], str]] = None) -> None:
        """Create the manager.

        Args:
            reader: Callable used to read a line, defaults to ``input``.
        """
        self._reader = reader or input
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one line of input.

        Supports ``!!`` to repeat the last command. End-of-file or Ctrl+C
        is treated as ``exit``.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        try:
            line = self._reader(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return "exit"
        line = line.strip()
        if line == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            line = self.history[-1]
            print(f"Repeating: {line}")
        if line:
            self.history.append(line)
        return line

    @staticmethod
    def parse(line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw input line.

        Returns:
            ``(command, args)`` where command is one of COMMANDS.

        Raises:
            ValueError: If the command is unknown.
        """
        parts = line.split()
        if not parts:
            raise ValueError("Empty command.")
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValueError(
                f"Unknown command '{parts[0]}'. Type 'help' for the list."
            )
        return name, parts[1:]

    @staticmethod
    def parse_int(token: object, low: int, high: int, label: str) -> int:
        """Parse and range-check an integer token.

        Args:
            token: Value to parse.
            low: Minimum allowed value (inclusive).
            high: Maximum allowed value (inclusive).
            label: Human-readable name used in error messages.

        Returns:
            The parsed integer.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(str(token).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} '{token}' is not an integer.") from exc
        if not low <= value <= high:
            raise ValueError(
                f"{label} {value} is out of range {low}-{high}."
            )
        return value

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[object]) -> List[int]:
        """Validate four map coordinates.

        Args:
            tokens: restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integer coordinates: restaurant_x restaurant_y "
                "customer_x customer_y."
            )
        return [cls.parse_int(t, config.COORD_MIN, config.COORD_MAX,
                              "Coordinate")
                for t in tokens]

    def prompt_coordinates(self) -> List[int]:
        """Interactively ask for the four order coordinates.

        Returns:
            List of four validated integers.
        """
        print("Enter restaurant_x restaurant_y customer_x customer_y "
              f"(integers {config.COORD_MIN}-{config.COORD_MAX}):")
        line = self.read_line("start> ")
        return self.parse_coordinates(line.split())
