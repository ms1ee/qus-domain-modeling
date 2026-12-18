"""Command-line interface: command parsing, validation and dispatch."""

import logging
import re

from display import DisplayManager
from location import MAP_SIZE
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

INT_PATTERN = re.compile(r"^[+-]?\d+$")
COORDINATE_NAMES = ("restaurant x", "restaurant y", "customer x", "customer y")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x/y, customer x/y, 0-800).
                       Prompts for the four values when omitted.
  status               Show funds, riders and their current orders.
  orders               Show details of all orders.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map with riders and orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  run                  Advance the simulation until all orders complete.
  history              Show the command history.
  help                 Show this help text.
  quit | exit          Leave the program.
Shortcuts: s=start, st=status, o=orders, r=riders, m=map, t=tick,
           h=help, q=quit, !! = repeat the previous command."""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system: SystemManager instance receiving the commands.
        display: DisplayManager used for output.
        planner: PathPlanner used to preview routes.
        command_history: List of executed command strings.
    """

    def __init__(self, system, display=None, input_func=input,
                 output_func=print):
        """Create the command interface.

        Args:
            system: SystemManager instance.
            display: Optional DisplayManager instance.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to write a line.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history = []
        self._input = input_func
        self._output = output_func
        self._commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }
        self._aliases = {
            "s": "start",
            "st": "status",
            "o": "orders",
            "r": "riders",
            "m": "map",
            "t": "tick",
            "h": "help",
            "q": "quit",
        }

    def _print(self, text=""):
        """Write a line through the configured output callable."""
        self._output(text)

    @staticmethod
    def parse_line(line):
        """Split a command line into a normalised command and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command, args)`` where command is lower-case.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings representing integers.

        Returns:
            List of four integers in order.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant x, restaurant y, "
                             "customer x, customer y")
        values = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            if not INT_PATTERN.match(str(token)):
                raise ValueError(f"{name} must be an integer, got '{token}'")
            value = int(token)
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"{name} must be between 0 and {MAP_SIZE}, got {value}")
            values.append(value)
        return values

    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print()
                break
            if not self.execute(line):
                break
        self.system.stop()
        self._print("Goodbye.")

    def execute(self, line):
        """Execute one command line.

        Args:
            line: Raw input line.

        Returns:
            False if the program should exit, True otherwise.
        """
        text = line.strip()
        if not text:
            return True
        if text == "!!":
            if not self.command_history:
                self._print("No previous command to repeat.")
                return True
            text = self.command_history[-1]

        command, args = self.parse_line(text)
        command = self._aliases.get(command, command)
        if command in ("quit", "exit"):
            return False

        self.command_history.append(text)
        handler = self._commands.get(command)
        if handler is None:
            self._print(f"Unknown command '{command}'. Type 'help' for help.")
            return True
        try:
            handler(args)
        except Exception as exc:  # error recovery keeps the loop alive
            logger.exception("Command '%s' failed", command)
            self._print(f"Error while running '{command}': {exc}")
        return True

    def _prompt_coordinates(self):
        """Ask the user for the four coordinates interactively.

        Returns:
            List of tokens entered by the user.
        """
        try:
            line = self._input(
                "Enter restaurant x, restaurant y, customer x, customer y "
                f"(0-{MAP_SIZE}): ")
        except (EOFError, KeyboardInterrupt):
            return []
        return [token for token in re.split(r"[\s,]+", line.strip()) if token]

    def cmd_start(self, args):
        """Create an order, assign a rider and show the planned route."""
        tokens = list(args) if args else self._prompt_coordinates()
        try:
            coords = self.parse_coordinates(tokens)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}")
            return

        restaurant = [coords[0], coords[1]]
        customer = [coords[2], coords[3]]
        try:
            result = self.system.submit_order(restaurant, customer)
        except ValueError as exc:
            self._print(f"Invalid order: {exc}")
            return

        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]
        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"  Restaurant: ({coords[0]}, {coords[1]}) -> grid cell "
                    f"{order.restaurant.cell()}, centre {order.restaurant.as_point()}")
        self._print(f"  Customer  : ({coords[2]}, {coords[3]}) -> grid cell "
                    f"{order.customer.cell()}, centre {order.customer.as_point()}")
        if new_rider is not None:
            self._print(f"New rider added: #{new_rider.rider_id} "
                        f"(funds now {self.system.funds}).")
        else:
            self._print(f"No new rider added (funds {self.system.funds}, "
                        f"recruitment threshold "
                        f"{self.system.config['recruit_threshold']}).")

        if rider is None:
            self._print("No rider available: the order is pending until a "
                        "rider is recruited.")
            return

        route, distance, ticks = self._preview_route(rider, order)
        self._print(f"Assigned to rider #{rider.rider_id} at "
                    f"({rider.x}, {rider.y}), speed {rider.speed} units/tick.")
        self._print(f"Planned route: distance {distance:.0f} units, "
                    f"estimated {ticks} tick(s) (pickup then delivery).")
        self._print(self.display.render_map(
            riders=self.system.riders,
            orders=[order],
            route_points=route,
            route_start=(rider.x, rider.y),
        ))

    def _preview_route(self, rider, order):
        """Plan the pickup-then-delivery route for a rider and order.

        Returns:
            Tuple ``(waypoints, distance, estimated_ticks)``.
        """
        start = (rider.x, rider.y)
        stops = [order.restaurant.as_point(), order.customer.as_point()]
        waypoints = self.planner.plan_route(start, stops)
        distance = self.planner.route_distance(start, waypoints)
        ticks = self.planner.estimate_ticks(distance, rider.speed)
        return waypoints, distance, ticks

    def cmd_status(self, args):
        """Print the system status snapshot."""
        self._print(self.display.render_status(self.system))

    def cmd_orders(self, args):
        """Print the order table."""
        self._print(self.display.render_orders(
            self.system.order_manager.order_list))

    def cmd_riders(self, args):
        """Print every rider status change."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map."""
        self._print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = 1
        if args:
            if not INT_PATTERN.match(args[0]) or int(args[0]) < 1:
                self._print("Invalid tick count; use a positive integer.")
                return
            count = min(int(args[0]), 10000)
        for _ in range(count):
            self.system.tick()
        self._print(f"Advanced {count} tick(s). Time={self.system.simulated_time}, "
                    f"active orders={len(self.system.order_manager.active_orders())}.")

    def cmd_run(self, args):
        """Run the simulation until every order is completed."""
        if not self.system.has_active_orders():
            self._print("No active orders to run.")
            return
        executed = self.system.run_until_idle()
        self._print(f"All active orders completed after {executed} tick(s). "
                    f"Time={self.system.simulated_time}.")

    def cmd_history(self, args):
        """Print the command history."""
        if not self.command_history:
            self._print("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {command}")

    def cmd_help(self, args):
        """Print the help text."""
        self._print(HELP_TEXT)
