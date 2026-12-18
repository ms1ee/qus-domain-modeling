"""Command parsing, shortcut handling, history and input validation."""

from typing import List, Tuple

from path_planner import MAP_SIZE

try:  # Enables arrow-key line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Raw commands entered so far, in order.
    """

    COMMANDS = ("start", "status", "orders", "riders", "map",
                "step", "save", "history", "help", "quit")
    ALIASES = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "step",
        "w": "save",
        "h": "history",
        "?": "help",
        "exit": "quit",
        "q": "quit",
    }

    def __init__(self) -> None:
        """Create the input manager with an empty history."""
        self.command_history: List[str] = []

    def read_line(self, prompt: str) -> str:
        """Read one stripped line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The entered text without surrounding whitespace.
        """
        return input(prompt).strip()

    def read_command(self, prompt: str = "dispatch> ") -> Tuple[str, List[str]]:
        """Read and parse one command.

        ``!!`` repeats the previous command.

        Args:
            prompt: Prompt text.

        Returns:
            Tuple ``(command_name, arguments)``. The name is empty for blank input.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        raw = self.read_line(prompt)
        if not raw:
            return "", []
        if raw == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            raw = self.command_history[-1]
            print(f"Repeating: {raw}")
        self.command_history.append(raw)
        return self.parse_command(raw)

    def parse_command(self, raw: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Args:
            raw: The raw input line.

        Returns:
            Tuple ``(command_name, arguments)``.
        """
        tokens = raw.replace(",", " ").split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        return name, tokens[1:]

    @staticmethod
    def validate_coordinates(tokens: List[str]) -> List[int]:
        """Validate the four order coordinates.

        Args:
            tokens: Expected to hold ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four integers in ``[0, 800]``.

        Raises:
            ValueError: With a user-facing message when validation fails.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}."
                )
            values.append(value)
        return values

    def show_history(self) -> str:
        """Return the numbered command history as text."""
        if not self.command_history:
            return "No commands in history."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self.command_history, 1))
