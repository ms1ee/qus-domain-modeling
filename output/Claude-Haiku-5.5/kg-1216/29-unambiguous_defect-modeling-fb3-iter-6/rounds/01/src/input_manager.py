"""Command parsing, input validation, history and the interactive loop."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from system import SystemManager

logger = logging.getLogger(__name__)

MAP_MIN = 0
MAP_MAX = 800
MAX_TICKS_PER_COMMAND = 1000
DEFAULT_SAVE_PATH = "state.json"

ALIASES = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [a]  Create an order (restaurant then customer, 0-800 each).
                             Without arguments you will be prompted.
  status               [s]  Show system funds, time and every rider's state and orders.
  orders               [o]  Show all orders with time, locations, distance and rider.
  riders               [r]  Show the full status change log of every rider.
  map                  [m]  Show the ASCII map with riders and active orders.
  tick [n]             [t]  Advance the simulation by n ticks (default 1).
  save [path]          [w]  Save state to a JSON file (default state.json).
  history                   Show previously entered commands.
  !! / !n                   Repeat the last command or the n-th history entry.
  help                 [h]  Show this help.
  quit / exit          [q]  Exit the program."""


class InputManager:
    """Parses user commands, validates input and dispatches to the system.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for all output rendering.
        command_history: Every command line accepted so far.
    """

    def __init__(self, system: SystemManager, display: Optional[DisplayManager] = None,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance to operate on.
            display: Optional DisplayManager; created if omitted.
            input_func: Function used to read lines (injectable for testing).
            output_func: Function used to print text (injectable for testing).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.input_func = input_func
        self.output_func = output_func
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable arrow-key editing and history when readline is available."""
        try:
            import readline  # noqa: F401
        except ImportError:
            pass

    @staticmethod
    def parse_line(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a normalized command and its arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple of (command name, argument list). Empty input yields ("", []).
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        command = parts[0].lower()
        command = ALIASES.get(command, command)
        return command, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the 0-800 range.

        Args:
            tokens: Four string tokens: restaurant_x, restaurant_y, customer_x, customer_y.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise ValueError(f"coordinate {value} is outside the {MAP_MIN}-{MAP_MAX} range")
            values.append(value)
        return values

    def handle_line(self, line: str) -> None:
        """Process one line of user input.

        Args:
            line: Raw command text.
        """
        stripped = line.strip()
        if not stripped:
            return
        if stripped.startswith("!"):
            expanded = self._expand_history(stripped)
            if expanded is None:
                self.output_func("Error: no matching entry in command history.")
                return
            stripped = expanded
        self.command_history.append(stripped)
        command, args = self.parse_line(stripped)
        handler = self._handlers.get(command)
        if handler is None:
            self.output_func(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self.output_func(f"Input error: {exc}")
        except RuntimeError as exc:
            self.output_func(f"Cannot complete command: {exc}")
        except Exception as exc:  # noqa: BLE001 - never crash the main loop
            logger.exception("Unexpected failure while handling '%s'", stripped)
            self.output_func(f"Unexpected internal error: {exc}. System state was preserved.")
            issues = self.system.check_consistency()
            for issue in issues:
                self.output_func(f"Consistency warning: {issue}")

    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        self.output_func("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output_func("")
                self.system.stop()
                break
            self.handle_line(line)

    def _expand_history(self, line: str) -> Optional[str]:
        """Resolve '!!' or '!n' shortcuts against the command history."""
        body = line[1:]
        if not self.command_history:
            return None
        if body == "!":
            return self.command_history[-1]
        if body.isdigit():
            index = int(body) - 1
            if 0 <= index < len(self.command_history):
                return self.command_history[index]
        return None

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and assign it to a rider.

        Args:
            args: Either four coordinates, or none to be prompted.
        """
        tokens = list(args)
        if not tokens:
            tokens = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.parse_coordinates(tokens)
        order, rider, new_rider = self.system.submit_order((coords[0], coords[1]),
                                                           (coords[2], coords[3]))
        route = self.system.order_manager.estimate_route(rider, order)
        distance = len(route)
        ticks = math.ceil(distance / rider.speed) if distance and rider.speed else 0
        self.output_func(self.display.render_start_summary(order, rider, new_rider, distance, ticks))
        self.output_func(self.display.render_map(
            riders=[rider],
            routes=[route],
            orders=self.system.order_manager.active_orders(),
        ))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot and consistency results."""
        self.output_func(self.display.render_status(self.system))
        issues = self.system.check_consistency()
        if issues:
            for issue in issues:
                self.output_func(f"Consistency warning: {issue}")
        else:
            self.output_func("Consistency check: OK")

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        self.output_func(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status change log for every rider."""
        self.output_func(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self.output_func(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders(),
        ))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        busy = sum(1 for rider in self.system.riders if not rider.is_idle())
        completed = len(self.system.order_manager.completed_orders())
        self.output_func(
            f"Advanced {count} tick(s). Time: {self.system.simulated_time}, "
            f"funds: {self.system.funds}, busy riders: {busy}, completed orders: {completed}"
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save state to {path}: {exc}") from None
        self.output_func(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history with 1-based indices."""
        if not self.command_history:
            self.output_func("No commands yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self.output_func(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        self.output_func(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation and exit the main loop."""
        self.system.stop()
        self.output_func("Goodbye.")
