"""Command parsing, input validation, history and command dispatch."""

import logging
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from path_planner import DEFAULT_PLANNER

try:
    import readline  # noqa: F401  (line editing and history on supported systems)
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800
MAX_TICKS_PER_COMMAND = 1000

ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Use '!!' to repeat the last command."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four integers if omitted.
  status (st)          Show funds, time, riders and active orders.
  orders (o)           Show all orders with timing and distance.
  riders (r)           Show each rider's status-change history.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  map                  Show the current map with riders and orders.
  history              Show previously entered commands.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Save state and exit."""


class InputManager:
    """Read commands from the user and dispatch them to the system.

    Attributes:
        system: The ``SystemManager`` being controlled.
        display: The ``DisplayManager`` used for output.
        command_history: Every accepted command line, in order.
    """

    def __init__(
        self,
        system: Any,
        display: DisplayManager,
        input_func: Callable[[str], str] = input,
    ) -> None:
        """Bind the manager to a system and a display.

        Args:
            system: The ``SystemManager`` instance.
            display: The ``DisplayManager`` instance.
            input_func: Function used to read lines (injectable for tests).
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "tick": self._cmd_tick,
            "map": self._cmd_map,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a lower-case command and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple of ``(command, arguments)``. The command is empty if the
            line is blank.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def validate_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate and convert four coordinate tokens.

        Args:
            tokens: Expected to be ``[rx, ry, cx, cy]`` as strings.

        Returns:
            The four integers.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or
                a value lies outside 0-800.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x "
                f"customer_y) but got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def execute(self, line: str) -> None:
        """Execute one command line.

        Args:
            line: The command text (already stripped and non-empty).

        Raises:
            ValueError: For invalid user input; the caller reports it.
        """
        command, args = self.parse_command(line)
        command = ALIASES.get(command, command)
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        print(BANNER)
        while self.system.running_state:
            try:
                raw = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = raw.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    print("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                print(f"Repeating: {line}")
            self.command_history.append(line)
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                logger.exception("unexpected error while executing '%s'", line)
                print("Unexpected internal error; system state preserved. See log.")

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign and show the route."""
        if args:
            tokens = args
        else:
            tokens = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.validate_coordinates(tokens)
        restaurant_pos = coords[:2]
        customer_pos = coords[2:]

        manager = self.system.order_manager
        order = manager.create_order(restaurant_pos, customer_pos)
        added = self.system.ensure_rider_for_order()
        rider = manager.assign_best(order)
        if rider is None:
            manager.remove_order(order)
            print("No rider available and recruitment is not possible (funds or capacity).")
            return

        route = DEFAULT_PLANNER.plan_route(rider.position, [order.restaurant, order.customer])
        distance = DEFAULT_PLANNER.path_length(rider.position, route)
        eta = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
        rc = DEFAULT_PLANNER.cell_center
        print(f"Order {order.id} created.")
        print(f"  Restaurant grid point : {order.restaurant} (cell {order.restaurant[0] // 100},{order.restaurant[1] // 100})")
        print(f"  Customer grid point   : {order.customer} (cell {order.customer[0] // 100},{order.customer[1] // 100})")
        print(f"  New rider added       : {'yes' if added else 'no'}")
        print(f"  Assigned rider        : {rider.rider_id} (state: {rider.state_name}, orders: {len(rider.orders)})")
        print(f"  Rider speed           : {rider.speed} units/tick")
        print(f"  Route distance        : {distance} units")
        print(f"  Estimated time        : {eta} ticks")
        print(self.display.render_map(riders=[rider], orders=[order], route=route))

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.render_orders(self.system.order_manager.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the status-change history of every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError(f"'{args[0]}' is not an integer") from exc
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        delivered = 0
        for _ in range(count):
            delivered += self.system.step()
        print(f"Advanced {count} tick(s). Time={self.system.simulated_time}, "
              f"orders delivered={delivered}, funds={self.system.funds}")

    def _cmd_map(self, args: List[str]) -> None:
        """Print the map with riders and active orders."""
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders(),
        ))

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running_state = False
        print("Exiting dispatch system.")
