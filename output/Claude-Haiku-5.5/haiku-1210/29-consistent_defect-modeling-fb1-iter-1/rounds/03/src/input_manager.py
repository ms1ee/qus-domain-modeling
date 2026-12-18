"""Command-line input handling: parsing, validation, dispatch and history."""

import logging
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Sequence

if TYPE_CHECKING:  # pragma: no cover
    from display import DisplayManager
    from system import SystemManager

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
MAX_TICKS_PER_COMMAND = 10000
DEFAULT_SAVE_PATH = "dispatch_state.json"

SHORTCUTS: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "check",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant then customer, 0-800 each)
  status (st)          Show funds, riders and their order lists
  orders (o)           Show all orders
  riders (r)           Show every rider's status change log
  map (m)              Show the ASCII map with riders and active orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  check (c)            Run system consistency checks
  save [path]          Save state to JSON (default dispatch_state.json)
  history              Show command history
  !!                   Repeat the previous command
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program"""


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Parse and validate four integer coordinates.

    Commas and spaces are both accepted as separators.

    Args:
        tokens: Tokens following the ``start`` command.

    Returns:
        List ``[rx, ry, cx, cy]`` of validated integers.

    Raises:
        ValueError: If the count is wrong, a token is not an integer, or a
            value is outside 0-800.
    """
    cleaned = " ".join(tokens).replace(",", " ").split()
    if len(cleaned) != 4:
        raise ValueError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
        )
    values: List[int] = []
    for token in cleaned:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"coordinate {value} is out of range ({COORD_MIN}-{COORD_MAX})"
            )
        values.append(value)
    return values


class InputManager:
    """Reads commands, validates them and drives the system.

    Attributes:
        system: The SystemManager being controlled.
        display: The DisplayManager used for output.
        command_history: Executed command lines in order.
    """

    def __init__(
        self,
        system: "SystemManager",
        display: "DisplayManager",
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: The system manager.
            display: The display manager.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to write output lines.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "check": self._cmd_check,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        while self.system.running_state:
            try:
                line = self._input("food-dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._out("\nExiting.")
                self.system.stop()
                break
            self.handle_line(line)

    def handle_line(self, line: str) -> bool:
        """Process one command line.

        Args:
            line: Raw input line.

        Returns:
            True while the system should keep running.
        """
        text = line.strip()
        if not text:
            return self.system.running_state
        if text == "!!":
            if not self.command_history:
                self._out("No previous command to repeat.")
                return self.system.running_state
            text = self.command_history[-1]
            self._out(f"Repeating: {text}")
        self.command_history.append(text)

        parts = text.split()
        name = parts[0].lower()
        name = SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self._out(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return self.system.running_state
        try:
            handler(parts[1:])
        except ValueError as exc:
            self._out(f"Input error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:
            logger.exception("command failed: %s", text)
            self._out(
                "An unexpected error occurred; system state was preserved. "
                "See the log for details."
            )
        return self.system.running_state

    def _out(self, text: str) -> None:
        """Write a line of output."""
        self._output(text)

    def _cmd_start(self, args: List[str]) -> None:
        """Submit an order: ``start rx ry cx cy``."""
        if not args:
            args = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        rx, ry, cx, cy = parse_coordinates(args)
        result = self.system.submit_order((rx, ry), (cx, cy))
        self._out(self.display.format_start_result(result))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        self._out(self.display.format_status())

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self._out(self.display.format_orders())

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the rider status change records."""
        self._out(self.display.format_riders())

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._out(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Raises:
            ValueError: If the tick count is not a positive integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}"
                )
        self.system.run_ticks(count)
        completed = len(self.system.order_manager.completed_orders())
        self._out(
            f"Advanced {count} tick(s). Current tick: {self.system.tick}. "
            f"Completed orders: {completed}."
        )

    def _cmd_check(self, args: List[str]) -> None:
        """Run consistency checks."""
        issues = self.system.consistency_check()
        if not issues:
            self._out("System state is consistent.")
        else:
            self._out("Consistency issues found:")
            for issue in issues:
                self._out(f"  - {issue}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._out(f"Could not save state: {exc}")
            return
        self._out(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Show executed command history."""
        if not self.command_history:
            self._out("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._out(f"{index:>4}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the command list."""
        self._out(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the program."""
        self.system.stop()
        self._out("Goodbye.")
