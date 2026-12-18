"""Command-line interaction: parsing, validation, dispatch and history."""

from __future__ import annotations

import logging
import math
import re
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "k": "tick",
    "a": "auto",
    "y": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Shortcut: s
  status               System funds, riders and their orders. Shortcut: t
  orders               All order details. Shortcut: o
  riders               Rider status-change log. Shortcut: r
  map                  ASCII map with riders and active orders. Shortcut: m
  tick [n]             Advance the simulation n ticks (default 1). Shortcut: k
  auto                 Run ticks until all orders are delivered. Shortcut: a
  history              Show command history. Shortcut: hist
  save [file]          Save state to JSON (default dispatch_state.json). Shortcut: y
  !!                   Repeat the previous command
  help                 Show this help. Shortcut: h or ?
  quit / exit          Exit the program. Shortcut: q / x"""


class InputManager:
    """Parses user commands and drives the SystemManager.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for all output.
        command_history: Every command entered, in order.
    """

    def __init__(self, system, display: Optional[DisplayManager] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        self.system = system
        self.display = display or DisplayManager()
        self.command_history: List[str] = []
        self._input = input_func or input
        self._output = output_func or print
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "auto": self.cmd_auto,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        self._setup_readline()

    @staticmethod
    def _setup_readline() -> None:
        """Enable arrow-key history editing when readline is available."""
        try:
            import readline  # noqa: F401  (side effect: line editing and history)
        except ImportError:
            logger.debug("readline not available; history arrows disabled")

    def run(self) -> None:
        """Main interactive loop; runs until quit/exit or end of input."""
        self._output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._output("")
                self.system.is_running = False
                break
            self.process_line(line)
        self._output("Goodbye.")

    def process_line(self, line: str) -> None:
        """Execute one line, converting any failure into a friendly message."""
        try:
            self.execute(line)
        except Exception as exc:  # error recovery: never crash the loop
            logger.exception("Command failed: %r", line)
            self._output(f"Error: {exc}. The system state has been preserved.")

    def execute(self, line: str) -> None:
        """Parse and run a single command line."""
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.command_history:
                self._output("No previous command to repeat.")
                return
            text = self.command_history[-1]
            self._output(f"Repeating: {text}")
        self.command_history.append(text)
        tokens = text.split()
        name = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        handler = self._commands.get(name)
        if handler is None:
            self._output(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return
        handler(tokens[1:])

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers but got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and show the assignment result and route map."""
        if args:
            raw_tokens = args
        else:
            raw = self._input("Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
            raw_tokens = [raw]
        tokens = [t for piece in raw_tokens for t in re.split(r"[,\s]+", piece) if t]
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self._output(f"Invalid input: {exc}. Expected 4 integers in 0-{MAP_SIZE}, "
                         "e.g. 'start 150 250 650 350'.")
            return

        order, added, rider = self.system.submit_order((rx, ry), (cx, cy))
        self._output(f"Order #{order.id} created at tick {self.system.current_tick}.")
        self._output(f"Restaurant grid location: {order.restaurant}  (input {rx}, {ry})")
        self._output(f"Customer grid location:   {order.customer}  (input {cx}, {cy})")
        self._output(f"New rider added: {'yes, +%d' % added if added else 'no'}")
        if rider is None:
            self._output("No rider could be assigned; the order remains pending.")
            return

        route = self.system.planner.plan_route(rider.position,
                                               [order.restaurant, order.customer])
        length = PathPlanner.route_length(rider.position, route)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        self._output(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick)")
        self._output(f"Route length: {length:.1f} units, estimated time: {eta} ticks")
        self._output(self.display.render_map(self.system.riders, [order], route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self._output(self.display.render_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders."""
        self._output(self.display.render_orders(self.system.order_manager.all_orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider status-change log."""
        self._output(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self._output(self.display.render_map(self.system.riders, self.system.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._output("Usage: tick [n] with n an integer between 1 and 10000.")
                return
        if not 1 <= count <= 10000:
            self._output("Usage: tick [n] with n an integer between 1 and 10000.")
            return
        for _ in range(count):
            self._report_deliveries(self.system.tick())
        self._output(f"Advanced {count} tick(s); current tick is {self.system.current_tick}.")

    def cmd_auto(self, args: List[str]) -> None:
        """Run ticks until every order is delivered (bounded for safety)."""
        limit = 5000
        ticks = 0
        while self.system.has_active_orders() and ticks < limit:
            self._report_deliveries(self.system.tick())
            ticks += 1
        if self.system.has_active_orders():
            self._output(f"Stopped after {ticks} ticks; some orders are still active.")
        else:
            self._output(f"All orders completed after {ticks} tick(s).")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._output("(no commands yet)")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._output(f"{index:>4}  {command}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._output(f"Could not save state to {path}: {exc}")
            return
        self._output(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        self._output(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False

    def _report_deliveries(self, completed) -> None:
        """Print a line for each order delivered in the last tick."""
        for order in completed:
            self._output(f"tick {self.system.current_tick}: Order #{order.id} delivered by "
                         f"rider #{order.rider_id} (time taken {order.time_taken} ticks)")
