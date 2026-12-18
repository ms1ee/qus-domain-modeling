"""Command parsing, shortcut expansion, history and input validation."""

from __future__ import annotations

from config import CONFIG

try:  # Optional: enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]


class InputManager:
    """Reads and validates user commands.

    Attributes:
        command_history: Every accepted command line, oldest first.
        last_command: The most recent command line.
    """

    ALIASES: dict[str, str] = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "step",
        "w": "save",
        "hist": "history",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self) -> None:
        """Create an input manager with empty history."""
        self.command_history: list[str] = []
        self.last_command: str = ""

    def read_line(self, prompt: str) -> str:
        """Read a raw line from standard input.

        Args:
            prompt: Prompt text.

        Returns:
            The stripped input line.

        Raises:
            EOFError: At end of input.
            KeyboardInterrupt: If the user interrupts.
        """
        return input(prompt).strip()

    def read_command(self, prompt: str = "dispatch> ") -> tuple[str, list[str]]:
        """Read and parse a command line.

        Args:
            prompt: Prompt text.

        Returns:
            Tuple of (command name, argument tokens). The command is empty
            when the line is blank or invalid.
        """
        return self.parse(self.read_line(prompt))

    def parse(self, line: str) -> tuple[str, list[str]]:
        """Parse a command line, expanding history references and aliases.

        Supports ``!!`` (repeat last command) and ``!n`` (repeat history
        entry n, 1-based).

        Args:
            line: Raw command line.

        Returns:
            Tuple of (command name, argument tokens).
        """
        line = line.strip().replace(",", " ")
        if not line:
            return "", []
        if line == "!!" or (line.startswith("!") and line[1:].isdigit()):
            if line == "!!":
                expanded = self.last_command
            else:
                index = int(line[1:]) - 1
                if not 0 <= index < len(self.command_history):
                    print(f"No history entry {line[1:]}.")
                    return "", []
                expanded = self.command_history[index]
            if not expanded:
                print("No previous command.")
                return "", []
            line = expanded
        self.command_history.append(line)
        self.last_command = line
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - platform dependent
                pass
        tokens = line.split()
        command = tokens[0].lower()
        command = self.ALIASES.get(command, command)
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: list[str]) -> list[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Exactly four tokens: restaurant_x restaurant_y
                customer_x customer_y.

        Returns:
            The four integer coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values: list[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= CONFIG["map_size"]:
                raise ValueError(
                    f"{value} is out of range 0-{CONFIG['map_size']}"
                )
            values.append(value)
        return values

    def read_coordinates(self, prompt: str) -> list[int] | None:
        """Prompt repeatedly until four valid coordinates are entered.

        Args:
            prompt: Prompt text.

        Returns:
            The coordinates, or None if the user cancels.
        """
        while True:
            line = self.read_line(prompt)
            if line.lower() in ("cancel", "c", "q"):
                return None
            tokens = line.replace(",", " ").split()
            try:
                return self.parse_coordinates(tokens)
            except ValueError as exc:
                print(f"Invalid input: {exc}. Try again or type 'cancel'.")
