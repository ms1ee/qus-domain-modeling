"""Command parsing, shortcut resolution and input validation."""

from typing import List, Optional, Sequence, Tuple

try:  # Enables line editing and up/down history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from path_planner import MAP_SIZE

COMMANDS = {
    "start", "status", "orders", "riders", "tick", "map",
    "history", "help", "save", "quit", "exit",
}
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "m": "map",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "sv": "save",
}
COORD_MIN = 0
COORD_MAX = MAP_SIZE


class CommandError(ValueError):
    """Raised for invalid commands or malformed input."""


class InputManager:
    """Reads, parses and validates user commands."""

    def __init__(self) -> None:
        """Create the input manager with an empty command history."""
        self.history: List[str] = []

    def read_command(self, prompt: str = "> ") -> Optional[Tuple[str, List[str]]]:
        """Read one command line.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            Tuple (command name, argument tokens), or None for blank input.

        Raises:
            CommandError: If the command is unknown.
        """
        text = input(prompt).strip()
        if not text:
            return None
        self.history.append(text)
        tokens = text.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        if name not in COMMANDS:
            raise CommandError(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
        return name, tokens[1:]

    def parse_coordinates(self, tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Validate four integer coordinates.

        Args:
            tokens: Exactly four tokens: restaurant_x restaurant_y
                customer_x customer_y.

        Returns:
            Tuple of four integers.

        Raises:
            CommandError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise CommandError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(tokens)})"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise CommandError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise CommandError(
                    f"Coordinate {value} out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values[0], values[1], values[2], values[3]

    def prompt_coordinates(self) -> Optional[Tuple[int, int, int, int]]:
        """Interactively ask for order coordinates until valid or cancelled.

        Returns:
            Tuple of four integers, or None if the user cancelled.
        """
        while True:
            line = input(
                "Restaurant x y, customer x y (4 integers, or 'cancel'): "
            ).strip()
            if line.lower() in ("cancel", "c", ""):
                return None
            try:
                return self.parse_coordinates(line.replace(",", " ").split())
            except CommandError as exc:
                print(f"Invalid input: {exc}. Please try again.")

    def parse_tick_steps(self, tokens: Sequence[str]) -> int:
        """Return the number of ticks requested by the tick command.

        Raises:
            CommandError: If the value is not an integer between 1 and 1000.
        """
        if not tokens:
            return 1
        try:
            steps = int(tokens[0])
        except ValueError:
            raise CommandError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= steps <= 1000:
            raise CommandError("Number of ticks must be between 1 and 1000")
        return steps
