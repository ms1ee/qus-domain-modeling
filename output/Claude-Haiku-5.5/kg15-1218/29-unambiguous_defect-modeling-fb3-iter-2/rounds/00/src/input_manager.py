"""Command parsing, input validation, command history and the interactive loop."""

import logging
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from order_model import COMPLETED
from path_planner import MAP_SIZE

logger = logging.getLogger(__name__)

COMMAND_ALIASES: Dict[str, str] = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "t": "tick", "tick": "tick",
    "m": "map", "map": "map",
    "sv": "save", "save": "save",
    "h": "history", "history": "history",
    "?": "help", "help": "help",
    "q": "quit", "quit": "quit", "exit": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Place an order: restaurant then customer coordinates (0-800).
                            Prompts for the four values if none are given.
  status               [st] Funds, tick, and every rider's position, state and orders.
  orders               [o]  All orders with timing, distance and assigned rider.
  riders               [r]  Full status-change log for every rider.
  map                  [m]  Show the current map with riders and active orders.
  tick [n]             [t]  Advance the simulation by n ticks (default 1).
  save [file]          [sv] Save the system state to a JSON file.
  history              [h]  Show the commands entered in this session.
  help                 [?]  Show this help.
  quit / exit          [q]  Leave the simulator."""

MAX_TICKS_PER_COMMAND = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"


class InputManager:
    """Reads user commands, validates them and dispatches to the system.

    Attributes:
        command_history: Raw command lines entered by the user.
    """

    def __init__(self, system: Any, display: Any,
                 input_func: Callable[[str], str] = input,
                 output: Callable[[str], Any] = print) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager instance.
            display: The DisplayManager instance.
            input_func: Function used to read a line (injectable for tests).
            output: Function used to print text (injectable for tests).
        """
        self.system = system
        self.display = display
        self._input = input_func
        self._output = output
        self.command_history: List[str] = []
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    # ------------------------------------------------------------ parsing
    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments."""
        parts = line.strip().split()
        if not parts:
            return "", []
        command = COMMAND_ALIASES.get(parts[0].lower(), parts[0].lower())
        return command, parts[1:]

    @staticmethod
    def parse_int(token: str) -> int:
        """Convert a token to an integer or raise a descriptive ValueError."""
        try:
            return int(token)
        except (TypeError, ValueError):
            raise ValueError(f"'{token}' is not an integer") from None

    @classmethod
    def parse_coordinates(cls, tokens: Sequence[str]) -> List[int]:
        """Parse and range-check four order coordinates.

        Accepts whitespace- or comma-separated values.

        Raises:
            ValueError: If the count, type or range of any value is wrong.
        """
        parts = [p for p in re.split(r"[\s,]+", " ".join(tokens)) if p]
        if len(parts) != 4:
            raise ValueError(
                "start expects exactly four integers: "
                "restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for part in parts:
            value = cls.parse_int(part)
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    # ---------------------------------------------------------- execution
    def execute(self, line: str) -> None:
        """Execute one command line.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        command, args = self.parse_command(line)
        if not command:
            return
        handler = self._commands.get(command)
        if handler is None:
            raise ValueError(f"unknown command '{command}'. Type 'help' for the list.")
        handler(args)

    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        self._output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._output("")
                self.system.shutdown()
                break
            if line is None or not line.strip():
                continue
            self.command_history.append(line.strip())
            try:
                self.execute(line)
            except ValueError as exc:
                self._output(f"Input error: {exc}")
            except Exception as exc:  # pylint: disable=broad-except
                logger.exception("Command failed: %s", line)
                self._output(f"Error: {exc}. The system state has been preserved.")
        self._output("Goodbye.")

    # ------------------------------------------------------------ helpers
    def _active_orders(self) -> List[Any]:
        return [o for o in self.system.order_manager.orders if o.status != COMPLETED]

    # ----------------------------------------------------------- handlers
    def _cmd_start(self, args: List[str]) -> None:
        tokens = list(args)
        if not tokens:
            self._output(
                "Enter restaurant_x restaurant_y customer_x customer_y (integers 0-800):"
            )
            tokens = [self._input("start> ")]
        values = self.parse_coordinates(tokens)
        result = self.system.submit_order(values)
        self._output(self.display.render_route_summary(result))
        self._output(self.display.render_map(
            riders=self.system.riders,
            orders=self._active_orders(),
            route=result["route"],
        ))

    def _cmd_status(self, _args: List[str]) -> None:
        self._output(self.display.render_status(self.system))

    def _cmd_orders(self, _args: List[str]) -> None:
        self._output(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        self._output(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        self._output(self.display.render_map(
            riders=self.system.riders, orders=self._active_orders()
        ))

    def _cmd_tick(self, args: List[str]) -> None:
        steps = self.parse_int(args[0]) if args else 1
        if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        self.system.run_ticks(steps)
        busy = sum(1 for rider in self.system.riders if rider.orders)
        self._output(
            f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}. "
            f"Busy riders: {busy}/{len(self.system.riders)}."
        )

    def _cmd_save(self, args: List[str]) -> None:
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not write '{path}': {exc}") from None
        self._output(f"System state saved to {path}.")

    def _cmd_history(self, _args: List[str]) -> None:
        if not self.command_history:
            self._output("No commands entered yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._output(f"{index:>4}  {entry}")

    def _cmd_help(self, _args: List[str]) -> None:
        self._output(HELP_TEXT)

    def _cmd_quit(self, _args: List[str]) -> None:
        self.system.shutdown()
