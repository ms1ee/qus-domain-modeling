"""Command-line interaction: parsing, validation, history and dispatch."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import LEGEND, DisplayManager
from order_model import STATUS_COMPLETED, Order
from path_planner import PathPlanner, Point
from system import SystemManager

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-1000)
  status               Show funds, riders and their orders
  orders               Show all orders
  riders               Show rider status change history
  map                  Show ASCII map with riders, places and routes
  tick [n]             Advance simulated time by n ticks (default 1)
  save [file]          Save state to JSON (default dispatch_state.json)
  history              Show command history
  !!                   Repeat the last command
  help / h / ?         Show this help
  quit / exit / q / e  Exit the program
Shortcuts: s, st, o, r, m, t, w, h, q, e"""


class InputManager:
    """Parses user commands, validates input and drives the simulation.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for all output formatting.
        command_history: List of previously entered commands.
    """

    COORD_MIN = 0
    COORD_MAX = 1000
    MAX_TICKS = 1000

    def __init__(self, system: SystemManager) -> None:
        """Create the input manager bound to a SystemManager."""
        self.system = system
        self.display = DisplayManager()
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            self.process_line(line)
        print("Goodbye.")

    def process_line(self, line: str) -> None:
        """Parse and execute a single command line with error recovery."""
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.command_history:
                print("No previous command to repeat.")
                return
            text = self.command_history[-1]
            print(f"Repeating: {text}")

        self.command_history.append(text)
        tokens = text.split()
        command = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        args = tokens[1:]

        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception:  # keep the program running
            logger.exception("Command '%s' failed", command)
            print("An unexpected error occurred; the system state was kept.")

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-1000.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs exactly 4 integers: restaurant x y, customer x y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not self.COORD_MIN <= value <= self.COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range "
                    f"{self.COORD_MIN}-{self.COORD_MAX}")
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Place a new order and report assignment and route information."""
        tokens = args
        if not tokens:
            tokens = input("Enter restaurant x y and customer x y: ").split()
        values = self.parse_coordinates(tokens)
        order, rider, recruited = self.system.submit_order(
            (values[0], values[1]), (values[2], values[3]))

        print(f"Restaurant grid coordinate: "
              f"({order.restaurant_x}, {order.restaurant_y})")
        print(f"Customer grid coordinate: "
              f"({order.customer_x}, {order.customer_y})")
        print(f"New rider added: {'yes' if recruited else 'no'}")
        if rider is None:
            print("No rider available; the order remains pending and will be "
                  "dispatched when a rider can be recruited.")
            return

        route_pick = PathPlanner().plan(rider.position, order.restaurant_pos)
        route_deliver = PathPlanner().plan(order.restaurant_pos,
                                           order.customer_pos)
        full_route: List[Point] = route_pick + route_deliver[1:]
        length = PathPlanner.route_length(full_route)
        ticks = math.ceil(length / rider.speed) if rider.speed else 0
        print(f"Assigned rider: {rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"Route length: {length} units, estimated time: {ticks} ticks")
        print(self.display.render_map([rider], [order], [full_route]))
        print(LEGEND)

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        pending = self.system.order_manager.pending_count()
        print(self.display.format_status(self.system.funds,
                                         self.system.current_time,
                                         self.system.riders, pending))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print all orders."""
        print(self.display.format_orders(
            self.system.order_manager.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print rider status change history."""
        print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders, places and active routes."""
        routes = []
        active_orders: List[Order] = []
        for rider in self.system.riders:
            order = rider.current_order
            if order is None:
                continue
            active_orders.append(order)
            target = (order.restaurant_pos
                      if order.status != "delivering" else order.customer_pos)
            routes.append(PathPlanner().plan(rider.position, target))
        print(self.display.render_map(self.system.riders, active_orders, routes))
        print(LEGEND)

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= self.MAX_TICKS:
                raise ValueError(f"tick count must be between 1 and {self.MAX_TICKS}")
        for _ in range(count):
            self.system.tick()
        completed = sum(1 for o in self.system.order_manager.all_orders()
                        if o.status == STATUS_COMPLETED)
        print(f"Time is now {self.system.current_time}. "
              f"Completed orders: {completed}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.command_history:
            print("No commands entered yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            print(f"  {index}. {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
