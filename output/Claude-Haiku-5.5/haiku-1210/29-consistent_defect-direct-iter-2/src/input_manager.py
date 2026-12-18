"""Command parsing, validation, shortcuts and history for the CLI."""

from typing import List, Optional, Tuple

from order import validate_coordinates

try:  # Optional: enables arrow-key line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

COMMAND_ALIASES = {
    "start": ("start", "s"),
    "status": ("status", "st"),
    "orders": ("orders", "o"),
    "riders": ("riders", "r"),
    "map": ("map", "m"),
    "tick": ("tick", "t"),
    "run": ("run",),
    "history": ("history", "hist"),
    "help": ("help", "h", "?"),
    "quit": ("quit", "exit", "q"),
}


class InputError(ValueError):
    """Raised when user input cannot be parsed or validated."""


class InputManager:
    """Reads and parses user commands.

    Attributes:
        history: Previously entered commands, oldest first.
    """

    def __init__(self) -> None:
        """Create an input manager with an empty history."""
        self.history: List[str] = []
        self._aliases = {
            alias: command
            for command, aliases in COMMAND_ALIASES.items()
            for alias in aliases
        }

    def read_command(self, prompt: str) -> str:
        """Read one raw line, supporting '!!' and '!n' history recall.

        Args:
            prompt: Prompt text shown to the user.

        Returns:
            The stripped command line (possibly recalled from history).

        Raises:
            EOFError: On end of input.
            InputError: If a history reference is invalid.
        """
        line = input(prompt).strip()
        if line == "!!":
            if not self.history:
                raise InputError("No previous command in history.")
            line = self.history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:]) - 1
            if not 0 <= index < len(self.history):
                raise InputError(f"No history entry {line[1:]}.")
            line = self.history[index]
        if line:
            self.history.append(line)
        return line

    def parse(self, line: str) -> Tuple[Optional[str], List[str]]:
        """Split a command line into a canonical command and arguments.

        Args:
            line: Raw command line.

        Returns:
            Tuple (command, args). command is "" for an empty line and None
            for an unknown command.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        command = self._aliases.get(tokens[0].lower())
        return command, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Convert four tokens into validated integer coordinates.

        Args:
            tokens: Four string tokens.

        Returns:
            List of four integers in the range 0-1000.

        Raises:
            InputError: If the input is malformed or out of range.
        """
        if len(tokens) != 4:
            raise InputError(
                "Expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y (0-1000)."
            )
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise InputError(f"'{token}' is not an integer.") from None
        try:
            return validate_coordinates(values)
        except ValueError as exc:
            raise InputError(str(exc)) from None

    def read_coordinates(self, prompt: str) -> List[int]:
        """Prompt for and parse four coordinates.

        Args:
            prompt: Prompt text.

        Returns:
            Four validated integers.

        Raises:
            InputError: If the input is invalid.
            EOFError: On end of input.
        """
        tokens = input(prompt).replace(",", " ").split()
        return self.parse_coordinates(tokens)
