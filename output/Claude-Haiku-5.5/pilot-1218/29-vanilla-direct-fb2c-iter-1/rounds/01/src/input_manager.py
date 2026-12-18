"""Command parsing, validation and dispatch for the interactive CLI."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from order import OrderManager
from order_model import Order
from path_planner import MAP_SIZE, PathPlanner, path_length
from rider import STATE_DELIVERING, Rider
from system import SystemManager

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 1000
HISTORY_LIMIT = 20

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "t": "tick",
    "tick": "tick",
    "hist": "history",
    "history": "history",
    "h": "help",
    "?": "help",
    "help": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order: restaurant x/y and customer x/y
                           (0-800). Prompts if no coordinates are given.
  status [st]              Show system funds, riders and their orders.
  orders [o]               Show all orders with time, distance and rider.
  riders [r]               Show every rider status change event log.
  map [m]                  Show the ASCII map with riders and orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  history [hist]           Show recent commands.
  help [h, ?]              Show this help.
  quit [q, exit]           Save (if configured) and exit."""


class InputManager:
    """Parses user commands, validates input and runs the main loop."""

    def __init__(self, system: SystemManager,
                 save_path: Optional[str] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        """Create the command interface.

        Args:
            system: Shared system manager.
            save_path: Optional JSON file to write on quit.
            input_func: Function used to read lines (defaults to input).
            output_func: Function used to print output (defaults to print).
        """
        self.system = system
        self.save_path = save_path
        self._input = input_func or input
        self._output = output_func or print
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.history: List[str] = []
        self._handlers: Dict[str, Callable[[Sequence[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def out(self, text: str = "") -> None:
        """Print a line of output."""
        self._output(text)

    def run(self) -> None:
        """Run the interactive loop until the system is stopped."""
        self.out("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self.out()
                self.cmd_quit([])
                break
            line = line.strip()
            if not line:
                continue
            self.history.append(line)
            try:
                self.execute(line)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Unexpected failure for command %r", line)
                self.out(f"Unexpected error: {exc}. State preserved.")
                problems = self.system.check_consistency()
                for problem in problems:
                    self.out(f"Consistency warning: {problem}")

    def execute(self, line: str) -> None:
        """Parse one command line and dispatch it.

        Args:
            line: Raw user input.

        Raises:
            ValueError: If the command is unknown or arguments are invalid.
        """
        tokens = line.split()
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            raise ValueError(
                f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
        self._handlers[name](tokens[1:])

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates.

        Commas or spaces may separate the values.

        Args:
            tokens: Textual coordinate tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        parts = " ".join(tokens).replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError("Expected four integers: restaurant_x "
                             "restaurant_y customer_x customer_y")
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is outside the range "
                                 f"0-{MAP_SIZE}")
            values.append(value)
        return values

    def _route_for_rider(self, rider: Rider) -> List:
        """Build the planned polyline covering all of a rider's orders.

        Args:
            rider: Rider whose queued orders are routed in sequence.

        Returns:
            Corner points starting at the rider's current position.
        """
        points = [rider.position]
        for index, order in enumerate(rider.orders):
            skip_pickup = index == 0 and rider.state == STATE_DELIVERING
            if not skip_pickup:
                points = self._extend(points, order.res_pos)
            points = self._extend(points, order.cus_pos)
        return points

    def _extend(self, points: List, target) -> List:
        """Append the planned street route from the last point to target."""
        leg = self.planner.plan_route(points[-1], target)
        return points + leg[1:]

    def cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, dispatch it and show the route.

        Args:
            args: Optional four coordinates; prompts when omitted.
        """
        if args:
            coords = self.parse_coordinates(args)
        else:
            answer = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            coords = self.parse_coordinates(answer.split())
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        order: Order = self.orders.create_order(restaurant, customer)
        assigned, recruited = self.system.dispatch_pending()

        rider = None
        for assigned_order, assigned_rider in assigned:
            if assigned_order is order:
                rider = assigned_rider
                break
        if rider is None:
            self.out(f"Order #{order.id} is pending: no rider available and "
                     f"funds are insufficient (funds={self.system.funds}).")
            return

        new_rider = recruited[-1] if recruited else None
        route = self._route_for_rider(rider)
        total = path_length(route)
        ticks = math.ceil(total / rider.speed) if rider.speed > 0 else 0

        self.out(f"Order #{order.id} accepted.")
        self.out(f"Restaurant grid point: {order.res_pos} "
                 f"(input {restaurant})")
        self.out(f"Customer grid point: {order.cus_pos} (input {customer})")
        if new_rider is not None:
            self.out(f"New rider added: yes (rider #{new_rider.rider_id}), "
                     f"funds now {self.system.funds}")
        else:
            self.out("New rider added: no")
        self.out(f"Assigned rider: #{rider.rider_id} at {rider.position}, "
                 f"speed {rider.speed} units/tick, status {rider.state_name}, "
                 f"queued orders {len(rider.orders)}")
        self.out(f"Estimated time: {ticks} ticks (route length {total} units)")
        self.out(self.display.render_map(
            self.system.riders, self.orders.active_orders(), route=route))

    def cmd_status(self, args: Sequence[str]) -> None:
        """Show system funds and every rider's state and orders."""
        self.out(self.display.render_status(self.system.funds,
                                            self.system.riders))
        pending = self.orders.pending_count()
        self.out(f"Pending orders: {pending}")

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Show details for every order."""
        self.out(self.display.render_orders(
            globalvar.get_value("orders", [])))

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Show every recorded rider status change."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: Sequence[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(self.system.riders,
                                         self.orders.active_orders()))

    def cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (1-1000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"Tick count must be between 1 and "
                             f"{MAX_TICKS_PER_COMMAND}")
        completed_before = sum(1 for o in globalvar.get_value("orders", [])
                               if o.status == "completed")
        for _ in range(count):
            self.system.tick()
        completed_after = sum(1 for o in globalvar.get_value("orders", [])
                              if o.status == "completed")
        self.out(f"Advanced {count} tick(s); time is now {self.system.time}. "
                 f"Orders completed: {completed_after - completed_before}.")

    def cmd_history(self, args: Sequence[str]) -> None:
        """Show recently entered commands."""
        recent = self.history[-HISTORY_LIMIT:]
        if not recent:
            self.out("No command history yet.")
            return
        start_index = len(self.history) - len(recent) + 1
        for offset, line in enumerate(recent):
            self.out(f"{start_index + offset:>4}  {line}")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Show the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> None:
        """Save state if a save path is configured and stop the loop."""
        if self.save_path:
            try:
                self.system.save_state(self.save_path)
                self.out(f"State saved to {self.save_path}.")
            except OSError as exc:
                self.out(f"Warning: could not save state: {exc}")
        self.system.stop()
        self.out("Goodbye.")
