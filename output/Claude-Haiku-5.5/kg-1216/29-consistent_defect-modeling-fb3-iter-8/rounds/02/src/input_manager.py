"""Command-line parsing, validation and dispatch."""

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from config import COORD_INPUT_MAX, COORD_INPUT_MIN, DEFAULT_STATE_PATH
from display import DisplayManager
from system import SystemManager

logger = logging.getLogger(__name__)

HELP_TEXT = """Available commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant x y, customer x y (0-1000).
                             Shows grid points, rider assignment, route and map.
  status               (st) Show system funds, riders and their orders.
  orders               (o)  Show details of every order.
  riders               (r)  Show the status-change log of every rider.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (w)  Save state (riders, orders, funds) as JSON.
  history              (hist) List previously entered commands.
  !! / !n                   Repeat the last command / the n-th command in history.
  help                 (h)  Show this help.
  quit | exit          (q)  Leave the program."""


class InputManager:
    """Parses user commands, validates arguments and calls the system.

    Attributes:
        system: The :class:`SystemManager` being controlled.
        display: The :class:`DisplayManager` used for output.
        command_history: Every executed command, in order.
    """

    ALIASES: Dict[str, str] = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "hist": "history",
        "q": "quit",
        "x": "exit",
    }
    MAX_TICKS_PER_COMMAND = 10000

    def __init__(self, system: SystemManager, display: DisplayManager,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        """Create the input manager.

        Args:
            system: System to control.
            display: Renderer for all output.
            input_func: Optional replacement for ``input`` (for embedding).
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func if input_func is not None else input
        self._output = output_func if output_func is not None else print
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }

    # ------------------------------------------------------------ utilities
    def _write(self, text: str = "") -> None:
        """Write a line to the output channel."""
        self._output(text)

    def _error(self, message: str) -> None:
        """Write a formatted error message."""
        self._output(f"Error: {message}")

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Text tokens, expected ``[rx, ry, cx, cy]``.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range of any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_INPUT_MIN <= value <= COORD_INPUT_MAX:
                raise ValueError(f"coordinate {value} is outside the range "
                                 f"{COORD_INPUT_MIN}-{COORD_INPUT_MAX}")
            values.append(value)
        return values

    @staticmethod
    def _parse_count(tokens: Sequence[str], maximum: int) -> int:
        """Parse an optional positive integer argument with an upper bound."""
        if not tokens:
            return 1
        try:
            count = int(tokens[0])
        except ValueError:
            raise ValueError(f"'{tokens[0]}' is not an integer") from None
        if not 1 <= count <= maximum:
            raise ValueError(f"count must be between 1 and {maximum}")
        return count

    def _expand_history(self, text: str) -> Optional[str]:
        """Expand ``!!`` or ``!n`` into a command from the history."""
        if text == "!!":
            if not self.command_history:
                self._error("no previous command")
                return None
            return self.command_history[-1]
        index_text = text[1:]
        if index_text.isdigit():
            index = int(index_text)
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._error(f"history entry {index} does not exist")
            return None
        self._error(f"unrecognised history reference '{text}'")
        return None

    # ------------------------------------------------------------- main loop
    def run(self) -> None:
        """Run the interactive command loop until the user quits."""
        self._write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._write()
                self.system.is_running = False
                break
            try:
                keep_running = self.handle_line(line)
            except (EOFError, KeyboardInterrupt):
                self._write()
                self.system.is_running = False
                break
            if not keep_running:
                break
        self._write("Goodbye.")

    def handle_line(self, line: str) -> bool:
        """Process one line of user input.

        Returns:
            False when the user asked to quit, True otherwise.
        """
        text = (line or "").strip()
        if not text:
            return True
        if text.startswith("!"):
            expanded = self._expand_history(text)
            if expanded is None:
                return True
            self._write(f"> {expanded}")
            text = expanded

        self.command_history.append(text)
        tokens = text.split()
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        args = tokens[1:]

        if name in ("quit", "exit"):
            self.system.is_running = False
            return False

        handler = self._commands.get(name)
        if handler is None:
            self._error(f"unknown command '{tokens[0]}'. Type 'help' for a list.")
            return True
        try:
            handler(args)
        except ValueError as exc:
            self._error(str(exc))
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # error recovery: keep the loop alive
            logger.exception("Command '%s' failed", text)
            self._error(f"unexpected failure ({exc}); the command was aborted.")
        return True

    # -------------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and show the assignment result and route map."""
        tokens = list(args)
        if not tokens:
            self._write("Enter: restaurant_x restaurant_y customer_x customer_y (0-1000)")
            tokens = self._input("start> ").split()
        coords = self.parse_coordinates(tokens)
        result = self.system.submit_order((coords[0], coords[1]), (coords[2], coords[3]))

        order = result["order"]
        rider = result["rider"]
        route = result["route"]
        rx, ry = order.restaurant
        cx, cy = order.customer
        self._write(f"Order #{order.id} created at tick {order.start_time}.")
        self._write(f"  Restaurant grid point: ({rx}, {ry})  "
                    f"input ({coords[0]}, {coords[1]})")
        self._write(f"  Customer grid point:   ({cx}, {cy})  "
                    f"input ({coords[2]}, {coords[3]})")
        if result["new_rider"]:
            self._write(f"  New rider added. System funds: {result['funds']}")
        else:
            self._write("  No new rider was added.")
        if rider is None or route is None:
            self._write("  Order is pending: no rider is available yet.")
            return
        self._write("  " + self.display.render_route_summary(route, rider))
        self._write(self.display.render_map(self.system.riders,
                                            self.system.active_orders(), route))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        pending = len(self.system.order_manager.pending)
        self._write(self.display.render_status(self.system.funds, self.system.riders,
                                               pending))

    def cmd_orders(self, args: List[str]) -> None:
        """Show the order table."""
        self._write(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider's status-change log."""
        self._write(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._write(self.display.render_map(self.system.riders,
                                            self.system.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock."""
        count = self._parse_count(args, self.MAX_TICKS_PER_COMMAND)
        completed = self.system.run_ticks(count)
        self._write(f"Advanced {count} tick(s). Simulated time: {self.system.simulated_time}. "
                    f"Orders completed: {completed}.")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state as JSON."""
        path = args[0] if args else DEFAULT_STATE_PATH
        if self.system.save_state(path):
            self._write(f"State saved to {path}.")
        else:
            self._error(f"could not save state to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously executed commands."""
        if not self.command_history:
            self._write("No commands in history.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._write(f"  {index:>3}  {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self._write(HELP_TEXT)
