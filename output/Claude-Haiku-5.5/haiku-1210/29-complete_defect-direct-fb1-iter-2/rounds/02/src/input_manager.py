"""Command parsing and input validation for the command-line interface."""

from typing import List, Optional, Tuple

try:
    from .path_planner import MAP_SIZE
except ImportError:  # loaded as a top-level module
    from path_planner import MAP_SIZE  # type: ignore

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows
    pass

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "save": "save",
    "quit": "quit", "exit": "quit", "q": "quit",
}


class InputManager:
    """Reads user input, parses commands and validates coordinates.

    Attributes:
        history: Non-empty command lines entered in this session.
    """

    def __init__(self) -> None:
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one stripped line and record it in the history.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped input line (may be empty).
        """
        line = input(prompt).strip()
        if line:
            self.history.append(line)
        return line

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a command line into a canonical command name and arguments.

        Args:
            line: Raw command text.

        Returns:
            Tuple ``(command_name, arguments)``.

        Raises:
            ValueError: If the line is empty or the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            raise ValueError("empty command")
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(f"unknown command '{tokens[0]}'. "
                             "Type 'help' for the command list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Text tokens for restaurant_x, restaurant_y, customer_x
                and customer_y.

        Returns:
            List of four integers in 0-800.

        Raises:
            ValueError: If the count is wrong, a token is not an integer or a
                value is out of range.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integer coordinates "
                             "(restaurant_x restaurant_y customer_x "
                             f"customer_y), got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside the range "
                                 f"0-{MAP_SIZE}")
            values.append(value)
        return values

    def prompt_coordinates(self) -> Optional[List[int]]:
        """Prompt repeatedly until valid coordinates or cancellation.

        Returns:
            Four validated integers, or None if the user pressed Enter.
        """
        print("Enter restaurant_x restaurant_y customer_x customer_y "
              f"(0-{MAP_SIZE}), or press Enter to cancel.")
        while True:
            line = self.read_line("start> ")
            if not line:
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Invalid input: {exc}. Try again.")
