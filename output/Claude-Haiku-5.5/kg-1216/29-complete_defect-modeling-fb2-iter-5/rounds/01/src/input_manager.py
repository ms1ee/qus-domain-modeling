"""Command parsing, validation and command history."""

from dataclasses import dataclass, field

from path_planner import MAP_SIZE

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "t": "tick",
    "tick": "tick",
    "m": "map",
    "map": "map",
    "hist": "history",
    "history": "history",
    "h": "help",
    "help": "help",
    "?": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

MAX_TICKS_PER_COMMAND = 10000


@dataclass
class Command:
    """A parsed user command.

    Attributes:
        name: Canonical command name (e.g. "start", "tick").
        arguments: Integer arguments provided on the command line.
        raw: The original input line.
    """

    name: str
    arguments: list = field(default_factory=list)
    raw: str = ""


class InputManager:
    """Parses user input lines and keeps the command history.

    Supports shortcut aliases (e.g. "s" for start), "!!" to repeat the last
    command, and records every accepted line in command_history.
    """

    def __init__(self):
        """Create an input manager with an empty history."""
        self.command_history: list = []

    @staticmethod
    def parse_int(token: str, label: str = "value") -> int:
        """Convert a token into an integer with a clear error message.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError:
            raise ValueError(f"{label} '{token}' is not an integer") from None

    @staticmethod
    def validate_coordinate(value: int, label: str) -> int:
        """Check that a coordinate is within 0-MAP_SIZE.

        Raises:
            ValueError: If the value is out of range.
        """
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} {value} is out of range 0-{MAP_SIZE}")
        return value

    def parse(self, line: str) -> Command:
        """Parse a raw input line into a Command.

        Args:
            line: The text entered by the user.

        Returns:
            A Command object.

        Raises:
            ValueError: For empty input, unknown commands, bad arguments or
                out-of-range coordinates.
        """
        text = (line or "").strip()
        if not text:
            raise ValueError("empty command")
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command to repeat")
            text = self.command_history[-1]

        tokens = text.split()
        alias = tokens[0].lower()
        name = COMMAND_ALIASES.get(alias)
        if name is None:
            raise ValueError(f"unknown command '{tokens[0]}' (type 'help')")
        args_tokens = tokens[1:]

        if name == "start":
            if len(args_tokens) > 4:
                raise ValueError("start takes exactly 4 coordinates")
            args = []
            labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
            for index, token in enumerate(args_tokens):
                value = self.parse_int(token, labels[index])
                args.append(self.validate_coordinate(value, labels[index]))
        elif name == "tick":
            if len(args_tokens) > 1:
                raise ValueError("tick takes at most one count argument")
            count = 1
            if args_tokens:
                count = self.parse_int(args_tokens[0], "tick count")
                if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                    raise ValueError(
                        f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}"
                    )
            args = [count]
        else:
            if args_tokens:
                raise ValueError(f"'{name}' does not take arguments")
            args = []

        return Command(name=name, arguments=args, raw=text)

    def record(self, line: str) -> None:
        """Store an accepted input line in the command history."""
        text = (line or "").strip()
        if text and text != "!!":
            self.command_history.append(text)

    def prompt_coordinates(self, input_func, existing=None) -> list:
        """Interactively collect the missing start coordinates.

        Args:
            input_func: Callable used to read a line (e.g. builtins.input).
            existing: Already-provided integer coordinates.

        Returns:
            A list of exactly four validated integers.
        """
        values = list(existing or [])
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        while len(values) < 4:
            label = labels[len(values)]
            try:
                raw = input_func(f"  {label} (0-{MAP_SIZE}): ")
                value = self.parse_int(raw.strip(), label)
                values.append(self.validate_coordinate(value, label))
            except ValueError as exc:
                print(f"Error: {exc}. Please try again.")
            except EOFError:
                raise
        return values
