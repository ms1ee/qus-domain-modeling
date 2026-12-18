"""Command-line parsing, validation, shortcuts and dispatch."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from order_model import ASSIGNED
from persistence import save_state
from system import SystemManager

LOGGER = logging.getLogger(__name__)

MAX_COORDINATE = 800
MAX_TICKS_PER_COMMAND = 100000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four integers if none are given.
  status (st)          Show funds, riders and their orders.
  orders (o)           Show all orders with timing and assignments.
  riders (r)           Show each rider's status-change log.
  map (m)              Show the ASCII map with riders and orders.
  tick (t) [n]         Advance the simulation by n ticks (default 1).
  save [path]          Save state to a JSON file (default state.json).
  history (hist)       Show command history.
  help (h)             Show this help.
  quit (q) / exit (e)  Leave the program.
Shortcut '!!' repeats the previous command."""

SHORTCUTS: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "q": "quit",
    "e": "exit",
    "hist": "history",
}


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Parse and validate four integer coordinates.

    Args:
        tokens: Four string tokens.

    Returns:
        List of four integers in range 0-800.

    Raises:
        ValueError: On wrong count, non-integer or out-of-range values.
    """
    if len(tokens) != 4:
        raise ValueError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
        )
    values: List[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not 0 <= value <= MAX_COORDINATE:
            raise ValueError(
                f"coordinate {value} is out of range 0-{MAX_COORDINATE}"
            )
        values.append(value)
    return values


class InputManager:
    """Reads user commands, validates them and invokes the system."""

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the command interface.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Function used to read a line (defaults to ``input``).
            output_func: Function used to print lines (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], Optional[bool]]] = {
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
            "exit": self._cmd_quit,
        }

    def output(self, text: str = "") -> None:
        """Print a line through the configured output function."""
        self.output_func(text)

    def run(self) -> None:
        """Run the interactive loop until quit/exit or end of input."""
        self.output("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.input_func("> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            if not self.execute(line):
                break
        self.output("Goodbye.")

    def execute(self, line: str) -> bool:
        """Execute one command line.

        Args:
            line: Raw user input.

        Returns:
            False if the program should exit, True otherwise.
        """
        raw = (line or "").strip()
        if not raw:
            return True
        if raw == "!!":
            if not self.command_history:
                self.output("No previous command to repeat.")
                return True
            raw = self.command_history[-1]
            self.output(f"Repeating: {raw}")

        self.command_history.append(raw)
        tokens = raw.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self.output(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
            return True
        try:
            result = handler(tokens[1:])
        except ValueError as exc:
            self.output(f"Error: {exc}")
            return True
        except Exception:  # Error recovery: keep the simulation running.
            LOGGER.exception("Unexpected error while running '%s'", raw)
            self.output("Unexpected internal error; attempting recovery.")
            for fix in self.system.check_consistency():
                self.output(f"  repaired: {fix}")
            return True
        return result is not False

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order and show assignment details and the route map."""
        if args:
            values = parse_coordinates(args)
        else:
            text = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            values = parse_coordinates(text.split())

        res = (values[0], values[1])
        cus = (values[2], values[3])
        riders_before = len(self.system.riders())
        order = self.system.submit_order(res, cus)
        riders_after = self.system.riders()
        new_riders = riders_after[riders_before:]

        self.output(f"Order #{order.id} created at tick {order.start_time}.")
        self.output(
            f"  Restaurant: input {order.raw_res_pos} -> grid cell "
            f"{_cell(order.res_pos)} center {order.res_pos}"
        )
        self.output(
            f"  Customer:   input {order.raw_cus_pos} -> grid cell "
            f"{_cell(order.cus_pos)} center {order.cus_pos}"
        )
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self.output(f"  New rider added: yes ({ids}), funds now {self.system.funds}")
        else:
            self.output("  New rider added: no")

        if order.status == ASSIGNED:
            rider = self.system.find_rider(order.rider_id)
            if rider is not None:
                self.output(f"  Assigned to rider #{rider.rider_id}.")
                self.output(self.display.route_report(rider, order))
                self.output(self.display.assignment_map(rider, order))
        else:
            self.output(
                f"  Order pending: no idle rider available "
                f"(funds {self.system.funds}, recruit needs funds >= 300)."
            )

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self.output(self.display.status_report())

    def _cmd_orders(self, args: List[str]) -> None:
        """Print all order details."""
        self.output(self.display.orders_report())

    def _cmd_riders(self, args: List[str]) -> None:
        """Print every rider's recorded status changes."""
        self.output(self.display.riders_report())

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        self.output(self.display.map_report())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}"
                )
        self.system.tick(count)
        self.output(f"Advanced {count} tick(s). Simulated time: {self.system.time}.")
        for rider in self.system.riders():
            if rider.orders or rider.state != 0:
                self.output(
                    f"  Rider #{rider.rider_id} at ({rider.x}, {rider.y}) "
                    f"{rider.state_name()}, orders {len(rider.orders)}"
                )

    def _cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else "state.json"
        try:
            save_state(path)
        except OSError as exc:
            raise ValueError(f"cannot write '{path}': {exc}") from None
        self.output(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.command_history:
            self.output("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self.output(f"  {index:>3}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        self.output(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> bool:
        """Stop the simulation and exit the loop."""
        self.system.stop()
        return False


def _cell(point: Sequence[int]) -> str:
    """Format a cell-center point as its grid cell index string."""
    return f"({int(point[0]) // 100}, {int(point[1]) // 100})"
