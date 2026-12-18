"""Command parsing, input validation and command dispatch."""

import logging
from typing import Callable, Dict, List, Sequence, Tuple

from display import DisplayManager
from grid_map import MAP_SIZE, GridMap
from system import SystemManager

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "q": "quit",
    "e": "exit",
}

COORDINATE_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
  status               Show funds, riders and their states.
  orders               Show details of all orders.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance simulated time by n ticks (default 1).
  history              Show command history.
  !!                   Repeat the previous command.
  help                 Show this help.
  quit / exit          Save state and exit.
Shortcuts: s, st, o, r, m, t, h, q, e"""


class InputManager:
    """Reads user commands, validates them and invokes handlers."""

    def __init__(self, system: SystemManager, display: DisplayManager,
                 reader: Callable[[str], str] = input,
                 writer: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            system: The system manager that executes commands.
            display: Renderer for all output.
            reader: Function used to read a line of input.
            writer: Function used to write output lines.
        """
        self.system = system
        self.display = display
        self.grid = GridMap()
        self.reader = reader
        self.writer = writer
        self.history: List[str] = []
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop: each iteration is one tick followed by one command."""
        self.writer("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running():
            self.system.tick()
            prompt = f"[tick {self.system.current_tick}] > "
            try:
                line = self.reader(prompt)
            except (EOFError, KeyboardInterrupt):
                self.writer("")
                self.cmd_quit([])
                break
            self.handle(line)

    def handle(self, line: str) -> None:
        """Parse and execute a single command line.

        Args:
            line: Raw user input.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.history:
                self.writer("Error: no command in history.")
                return
            text = self.history[-1]
            self.writer(f"Repeating: {text}")
        self.history.append(text)
        tokens = text.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            self.writer(f"Error: unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        try:
            handler(tokens[1:])
        except ValueError as exc:
            self.writer(f"Input error: {exc}")
        except Exception as exc:  # error recovery keeps the simulation alive
            logger.exception("Command '%s' failed", name)
            self.writer(f"Internal error: {exc}. System state preserved.")

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in range 0-800.

        Args:
            tokens: Four string tokens.

        Returns:
            The four integer coordinates.

        Raises:
            ValueError: If the count, type or range of any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for label, token in zip(COORDINATE_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{label} '{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{label} {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and show the assignment result and route map."""
        if args:
            tokens = args
        else:
            tokens = self.reader("Enter restaurant_x restaurant_y customer_x customer_y (0-800): ").split()
        values = self.parse_coordinates(tokens)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        result = self.system.place_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        rcol, rrow = self.grid.to_cell(*restaurant)
        ccol, crow = self.grid.to_cell(*customer)
        self.writer(f"Order #{order.id} created at tick {order.start_time}")
        self.writer(
            f"  Restaurant: input {restaurant} -> grid cell ({rcol},{rrow}) "
            f"center ({order.restaurant_x},{order.restaurant_y})"
        )
        self.writer(
            f"  Customer:   input {customer} -> grid cell ({ccol},{crow}) "
            f"center ({order.customer_x},{order.customer_y})"
        )
        if new_rider is not None:
            self.writer(f"  New rider added: #{new_rider.rider_id}")
        else:
            self.writer("  New rider added: no")
        if rider is not None:
            self.writer(f"  Assigned to rider #{rider.rider_id}")
            self.writer(self.display.render_route(rider, order))
        else:
            self.writer("  No rider available; order is queued.")

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        riders = self.system.get_riders()
        pending = len(globalvar_pending())
        self.writer(self.display.render_status(self.system.funds, riders,
                                               self.system.current_tick, pending))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        from globalvar import get_value
        self.writer(self.display.render_orders(get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the recorded rider status changes."""
        self.writer(self.display.render_rider_log(self.system.get_riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        from globalvar import get_value
        orders = get_value("orders", [])
        self.writer(self.display.render_map(self.system.get_riders(), orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time by the given number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count '{args[0]}' is not an integer") from None
            if not 1 <= count <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        self.writer(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")

    def cmd_history(self, args: List[str]) -> None:
        """Show previously entered commands."""
        if not self.history:
            self.writer("History is empty.")
            return
        for index, entry in enumerate(self.history, start=1):
            self.writer(f"{index:4d}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help text."""
        self.writer(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Save the system state and stop the main loop."""
        self.system.shutdown()
        self.writer("Goodbye.")


def globalvar_pending() -> List:
    """Return the list of queued orders from the global store."""
    from globalvar import get_value
    return get_value("pending_orders", []) or []
