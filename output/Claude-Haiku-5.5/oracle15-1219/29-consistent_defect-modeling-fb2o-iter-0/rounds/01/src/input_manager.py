"""Command parsing, validation and execution for the dispatch CLI."""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Sequence, Tuple

try:  # Enables arrow-key history on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

from path_planner import PathPlanner, Route

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS_PER_COMMAND = 10000

ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "e": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x/y, customer x/y, 0-1000).
                       Prompts for values if omitted.
  status (st)          Show funds, riders, their states and order lists.
  orders (o)           Show all orders with time, distance and rider.
  riders (r)           Show every rider status change log.
  map (m)              Show the ASCII map with riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file] (sv)     Save the system state to a JSON file.
  history (hist)       Show the command history.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q) / exit (e)  Leave the program.
Note: coordinates 800-1000 are placed in the last grid cell (700).
"""


def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
    """Validate and convert four command tokens into integer coordinates.

    Args:
        tokens: Exactly four strings: restaurant_x, restaurant_y,
            customer_x, customer_y.

    Returns:
        A tuple of four integers.

    Raises:
        ValueError: If the count is wrong, a token is not an integer, or a
            value is outside the range 0-1000.
    """
    if len(tokens) != 4:
        raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                         "customer_x customer_y")
    values: List[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(f"coordinate {value} out of range "
                             f"{COORD_MIN}-{COORD_MAX}")
        values.append(value)
    return values[0], values[1], values[2], values[3]


class InputManager:
    """Parses user commands and routes them to the appropriate handlers.

    Attributes:
        command_history: Every command entered, in order.
    """

    def __init__(self, system, order_manager, display) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history: List[str] = []
        self._planner = PathPlanner()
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
            "exit": self._cmd_quit,
        }

    def handle(self, line: str) -> None:
        """Parse and execute one command line.

        Errors are reported to the user rather than raised.

        Args:
            line: Raw input line.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.command_history:
                print("No previous command.")
                return
            text = self.command_history[-1]
            print(f"Repeating: {text}")
        self.command_history.append(text)
        parts = text.split()
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
            return
        try:
            handler(parts[1:])
        except ValueError as exc:
            print(f"Invalid input: {exc}")
        except Exception as exc:  # keep the simulation alive on errors
            logger.exception("command '%s' failed", text)
            print(f"Error executing '{text}': {exc}")

    def advance(self, ticks: int = 1) -> None:
        """Advance the simulation by ``ticks`` units of time.

        Each tick retries pending orders and then moves every rider.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(max(0, int(ticks))):
            self.order_manager.retry_pending()
            self.system.tick()

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it."""
        tokens = list(args)
        if not tokens:
            tokens = input("Enter restaurant_x restaurant_y customer_x "
                           "customer_y: ").split()
        rx, ry, cx, cy = parse_coordinates(tokens)
        order = self.order_manager.create_order((rx, ry), (cx, cy))
        riders_before = len(self.system.riders)
        rider = self.order_manager.dispatch(order)
        new_rider = len(self.system.riders) > riders_before

        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"  Restaurant grid cell: {order.restaurant_pos}")
        print(f"  Customer grid cell:   {order.customer_pos}")
        print(f"  Distance: {order.distance:.0f} units")
        print(f"New rider added: {'yes' if new_rider else 'no'}")
        if rider is None:
            print("No rider available. The order stays pending and will be "
                  "retried every tick.")
            return

        route = self._build_route(rider, order)
        eta = math.ceil(route.length / rider.speed) if rider.speed else 0
        queued = " (queued behind existing orders)" \
            if rider.active_order_count() > 1 else ""
        print(f"Assigned to rider #{rider.rider_id}{queued}")
        print(f"  Speed: {rider.speed} units/tick")
        print(f"  Route length: {route.length} units, "
              f"estimated time: {eta} ticks")
        print(self.display.render_map(self.system.riders,
                                      self.order_manager.all_orders(), route))

    def _build_route(self, rider, order) -> Route:
        """Build a multi-destination route: rider -> restaurant -> customer."""
        to_restaurant = self._planner.plan(rider.position,
                                           order.restaurant_pos)
        to_customer = self._planner.plan(order.restaurant_pos,
                                         order.customer_pos)
        points = list(to_restaurant.points) + list(to_customer.points[1:])
        return Route(points)

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print all orders."""
        print(self.display.render_orders(self.order_manager.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the status change log of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders,
                                      self.order_manager.all_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by an optional number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be 1-{MAX_TICKS_PER_COMMAND}")
        self.advance(count)
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.current_tick}")

    def _cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file."""
        path = args[0] if args else None
        if self.system.save_state(path):
            print(f"State saved to {path or self.system.config['state_file']}")
        else:
            print("Failed to save state. See dispatch.log for details.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            print("No commands entered yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Exiting dispatch simulator.")
