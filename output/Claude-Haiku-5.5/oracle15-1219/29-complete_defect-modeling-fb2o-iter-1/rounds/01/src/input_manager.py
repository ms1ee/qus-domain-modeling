"""Command parsing, validation, and dispatch for the command-line menu."""

import logging
import math

from display import DisplayManager
from order_model import ORDER_COMPLETED
from path_planner import MAP_SIZE, PathPlanner, cell_index
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Create an order (restaurant then customer, 0-800)
  status  (s)           Show system funds, time, riders and their orders
  orders  (o)           Show all orders
  riders  (r)           Show rider state change records
  map     (m)           Show the ASCII map
  tick [n]  (t, w)      Advance the simulation by n ticks (default 1)
  save [file]           Save the system state as JSON
  history (hist)        Show command history
  !!                    Repeat the previous command
  help    (h, ?)        Show this help
  quit / exit (q, x)    Exit the program"""


class InputManager:
    """Parses user commands and invokes the matching action.

    Attributes:
        command_history: List of executed command lines.
    """

    ALIASES = {
        "s": "status",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "tick",
        "q": "quit",
        "x": "exit",
        "h": "help",
        "?": "help",
        "hist": "history",
    }

    def __init__(self, system, order_manager, display=None, reader=input):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance (created when omitted).
            reader: Callable used to read extra input (for prompts).
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display or DisplayManager()
        self.reader = reader
        self.command_history = []
        self._handlers = {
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
            "exit": self.cmd_quit,
        }

    def handle(self, line):
        """Process one command line and return the output text.

        Args:
            line: Raw input line.

        Returns:
            Text to print (may be empty).
        """
        line = (line or "").strip()
        if not line:
            return ""
        if line == "!!":
            if not self.command_history:
                return "No previous command."
            line = self.command_history[-1]
        tokens = line.split()
        name = self.ALIASES.get(tokens[0].lower(), tokens[0].lower())
        args = tokens[1:]
        handler = self._handlers.get(name)
        if handler is None:
            return (f"Unknown command '{tokens[0]}'. "
                    "Type 'help' for the command list.")
        self.command_history.append(line)
        try:
            return handler(args)
        except ValueError as exc:
            logger.info("Rejected command %r: %s", line, exc)
            return f"Error: {exc}"

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Iterable of string tokens.

        Returns:
            List of four ints in range 0-800.

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        parts = []
        for token in tokens:
            cleaned = token.replace(",", " ").replace("[", " ")
            cleaned = cleaned.replace("]", " ")
            parts.extend(cleaned.split())
        if len(parts) != 4:
            raise ValueError("Expected exactly 4 integer coordinates: "
                             "restaurant_x restaurant_y customer_x "
                             "customer_y.")
        values = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer.")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}.")
            values.append(value)
        return values

    @staticmethod
    def _path_length(start, waypoints):
        """Return the Manhattan length of a waypoint chain."""
        return PathPlanner().route_length(start, waypoints)

    def _active_orders(self):
        """Return orders that are not yet completed."""
        return self.order_manager.active_orders()

    def cmd_start(self, args):
        """Create an order, assign a rider, and show the route map.

        Args:
            args: Four coordinate tokens, or none to be prompted.

        Returns:
            Output text.
        """
        if not args:
            args = self.reader(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = self.parse_coordinates(args)
        order = self.order_manager.create_order(values[:2], values[2:])
        riders_before = len(self.system.riders)
        recruited = self.system.check_recruitment() is not None
        rider = self.order_manager.assign_order(order)
        new_rider = recruited or len(self.system.riders) > riders_before

        restaurant = (order.restaurant_x, order.restaurant_y)
        customer = (order.customer_x, order.customer_y)
        start = (rider.x, rider.y)
        leg1 = self.display.planner.plan_route(start, restaurant)
        leg2 = self.display.planner.plan_route(restaurant, customer)
        speed = max(1, rider.speed)
        pickup_ticks = math.ceil(self._path_length(start, leg1) / speed)
        delivery_ticks = math.ceil(
            self._path_length(restaurant, leg2) / speed)
        route_points = self.display.sample_route(start, leg1 + leg2)

        rx, ry, cx, cy = values
        lines = [
            f"Order #{order.id} accepted at tick {order.start_time}.",
            f"Restaurant input ({rx},{ry}) -> grid cell "
            f"({cell_index(rx)},{cell_index(ry)}), center "
            f"({order.restaurant_x},{order.restaurant_y})",
            f"Customer input ({cx},{cy}) -> grid cell "
            f"({cell_index(cx)},{cell_index(cy)}), center "
            f"({order.customer_x},{order.customer_y})",
            f"Assigned to rider #{rider.rider_id} "
            f"(state: {STATE_NAMES[rider.state]}).",
            f"New rider added: {'yes' if new_rider else 'no'}",
            f"Speed: {rider.speed} units/tick | Distance: "
            f"{order.distance:.0f} units | Estimated time: "
            f"{pickup_ticks + delivery_ticks} ticks "
            f"(pickup {pickup_ticks}, delivery {delivery_ticks}; "
            "ignores queued orders)",
            "Route map:",
            self.display.render_map(self.system.riders,
                                    self._active_orders(),
                                    route=route_points),
        ]
        return "\n".join(lines)

    def cmd_status(self, args):
        """Show the system status snapshot."""
        return self.display.render_status(self.system.simulated_time,
                                          self.system.funds,
                                          self.system.riders)

    def cmd_orders(self, args):
        """Show details for all orders."""
        return self.display.render_orders(self.order_manager.list_orders())

    def cmd_riders(self, args):
        """Show rider state change records."""
        return self.display.render_rider_log(self.system.riders)

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        return self.display.render_map(self.system.riders,
                                       self._active_orders())

    def cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args: Optional number of ticks.

        Returns:
            Output text.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.")
            if not 1 <= steps <= 10000:
                raise ValueError("Tick count must be between 1 and 10000.")
        self.system.tick(steps)
        return (f"Advanced {steps} tick(s). "
                f"Simulated time is now {self.system.simulated_time}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            return f"Error: could not save state: {exc}"
        return f"State saved to {path}."

    def cmd_history(self, args):
        """Show the command history."""
        if not self.command_history:
            return "History is empty."
        return "\n".join(f"{i}: {cmd}"
                         for i, cmd in enumerate(self.command_history, 1))

    def cmd_help(self, args):
        """Show the command help text."""
        return HELP_TEXT

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        return "Goodbye."


__all__ = ["InputManager", "ORDER_COMPLETED"]
