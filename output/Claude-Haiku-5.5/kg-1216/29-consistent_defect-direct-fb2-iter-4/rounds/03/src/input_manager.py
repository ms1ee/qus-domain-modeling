"""Command parsing, shortcut resolution, history and input validation."""

from typing import List, Tuple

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
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "exit": "quit",
    "q": "quit",
}

COORD_MIN = 0
COORD_MAX = 1000
MAX_HISTORY = 100


class InputError(Exception):
    """Raised for malformed or invalid user input."""


class InputManager:
    """Parses commands and validates user-supplied values.

    Attributes:
        history: Previously entered command lines (most recent last).
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The raw line without the trailing newline.
        """
        return input(prompt)

    def record(self, text: str) -> None:
        """Append a command to the history, keeping the last ``MAX_HISTORY``."""
        self.history.append(text)
        if len(self.history) > MAX_HISTORY:
            del self.history[0]

    def resolve(self, line: str) -> Tuple[str, str, List[str]]:
        """Expand history references and map the command word to a handler name.

        Supported shortcuts: ``!!`` repeats the last command, ``!n`` repeats
        history entry n (1-based), and single-letter aliases such as ``s``,
        ``o``, ``r``, ``m``, ``t``, ``q``, ``h``.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(expanded_text, command_name, arguments)``.

        Raises:
            InputError: If the input is empty, refers to missing history, or
                names an unknown command.
        """
        text = line.strip()
        if not text:
            raise InputError("Empty command. Type 'help' for a list of commands.")
        if text == "!!":
            if not self.history:
                raise InputError("No previous command in history.")
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"History entry {index} does not exist.")
            text = self.history[index - 1]

        parts = text.split()
        command = COMMAND_ALIASES.get(parts[0].lower())
        if command is None:
            raise InputError(f"Unknown command '{parts[0]}'. Type 'help' for a list of commands.")
        return text, command, parts[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Accepts whitespace- or comma-separated values.

        Args:
            tokens: Tokens typed by the user.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            InputError: If the count, type or range of any value is invalid.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise InputError(
                "Expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y."
            )
        values: List[int] = []
        names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
        for name, part in zip(names, parts):
            try:
                value = int(part)
            except ValueError as exc:
                raise InputError(f"{name} must be an integer, got '{part}'.") from exc
            if not COORD_MIN <= value <= COORD_MAX:
                raise InputError(
                    f"{name} = {value} is out of range ({COORD_MIN}-{COORD_MAX})."
                )
            values.append(value)
        return values

    def parse_tick_count(self, tokens: List[str]) -> int:
        """Parse the optional tick count argument of the ``tick`` command.

        Args:
            tokens: Arguments after the command word.

        Returns:
            Number of ticks (default 1, range 1-10000).

        Raises:
            InputError: If the value is not an integer in range.
        """
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError as exc:
            raise InputError(f"Tick count must be an integer, got '{tokens[0]}'.") from exc
        if not 1 <= count <= 10000:
            raise InputError("Tick count must be between 1 and 10000.")
        return count
