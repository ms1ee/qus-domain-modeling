"""Command parsing, shortcut resolution, history and input validation."""

from typing import List, Tuple

MIN_COORD = 0
MAX_COORD = 800


class InputManager:
    """Parses user command lines and validates coordinate input.

    Shortcuts: s=start, st=status, o=orders, r=riders, m=map, tk=tick,
    ru=run, hi=history, h/?=help, q=quit, x=exit. Type ``!!`` to repeat the
    previous command.
    """

    COMMANDS = (
        "start", "status", "orders", "riders", "map", "tick", "run",
        "history", "save", "help", "quit", "exit",
    )
    SHORTCUTS = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "tk": "tick",
        "ru": "run",
        "hi": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self) -> None:
        """Create an input manager with an empty command history."""
        self.history: List[str] = []

    def read_line(self, prompt: str = "dispatch> ") -> str:
        """Read one raw line from standard input.

        Raises:
            EOFError: When input is closed.
        """
        return input(prompt)

    def parse(self, line: str) -> Tuple[str, List[str]]:
        """Parse a command line into a command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, arguments)`` with shortcuts resolved.

        Raises:
            ValueError: If the command is unknown or nothing can be repeated.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            text = self.history[-1]
        tokens = text.split()
        if not tokens:
            raise ValueError("Empty command.")
        self.history.append(text)
        head = tokens[0].lower()
        command = self.SHORTCUTS.get(head, head)
        if command not in self.COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Validate four integer tokens ``[res_x, res_y, cus_x, cus_y]``.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected four integers: restaurant_x restaurant_y customer_x customer_y."
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(f"Coordinate {value} is outside {MIN_COORD}-{MAX_COORD}.")
            values.append(value)
        return values

    def prompt_coordinates(self) -> List[str]:
        """Interactively ask the user for the four order coordinates."""
        line = self.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        return line.split()
