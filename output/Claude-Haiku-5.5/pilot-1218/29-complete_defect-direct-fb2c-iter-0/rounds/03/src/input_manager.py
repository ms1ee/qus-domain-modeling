"""Command parsing, input validation and command history."""

from path_planner import validate_coordinate

COMMANDS = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history",
    "save": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_LABELS = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]


def parse_single(token):
    """Parse one coordinate token into a validated integer.

    Args:
        token (str): Text token to parse.

    Returns:
        int: The coordinate.

    Raises:
        ValueError: If the token is not an integer or is out of range.
    """
    try:
        value = int(token)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{token}' is not an integer") from exc
    try:
        return validate_coordinate(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(str(exc)) from exc


def parse_coordinates(tokens):
    """Parse exactly four coordinate tokens.

    Args:
        tokens (list[str]): ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        list[int]: Four validated integers.

    Raises:
        ValueError: If the count is wrong or any token is invalid.
    """
    if len(tokens) != 4:
        raise ValueError("expected 4 coordinates: restaurant_x restaurant_y customer_x customer_y")
    return [parse_single(token) for token in tokens]


class InputManager:
    """Reads user input, expands history shortcuts and parses commands."""

    def __init__(self, input_func=input, history_limit=100):
        """Create the input manager.

        Args:
            input_func (callable): Function used to read a line (default ``input``).
            history_limit (int): Maximum number of remembered commands.
        """
        self._input = input_func
        self.history = []
        self.history_limit = max(1, int(history_limit))

    def read_line(self, prompt="> "):
        """Read one line from the user.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: The stripped line; "quit" on end of input.
        """
        try:
            raw = self._input(prompt)
        except EOFError:
            return "quit"
        return raw.strip()

    def resolve(self, line):
        """Expand history shortcuts ``!!`` and ``!n``.

        Args:
            line (str): Raw input line.

        Returns:
            str: The command to execute.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("no previous command in history")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history entry {index}")
            return self.history[index - 1]
        return line

    def record(self, line):
        """Store a command in the history.

        Args:
            line (str): Executed command.
        """
        if not line:
            return
        self.history.append(line)
        if len(self.history) > self.history_limit:
            del self.history[: len(self.history) - self.history_limit]

    def parse(self, line):
        """Split a command line into a canonical command name and arguments.

        Args:
            line (str): Command text.

        Returns:
            tuple[str | None, list[str]]: Command name (None for blank input)
            and the remaining tokens.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return None, []
        command = COMMANDS.get(tokens[0].lower())
        if command is None:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for a list of commands.")
        return command, tokens[1:]

    def prompt_coordinates(self):
        """Interactively ask for the four coordinates of an order.

        Returns:
            list[int] | None: The coordinates, or None if the user cancelled
            by entering a blank line.
        """
        print("Enter coordinates in the range 0-800 (leave blank to cancel).")
        values = []
        for label in COORDINATE_LABELS:
            while True:
                raw = self.read_line(f"{label}: ")
                if raw == "":
                    return None
                try:
                    values.append(parse_single(raw))
                    break
                except ValueError as exc:
                    print(f"Invalid input: {exc}. Please try again.")
        return values
