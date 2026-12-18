"""Command parsing, input validation, and the interactive loop."""

import logging
import math

from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner, route_length
from system import DispatchError

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant, then customer; 0-800).
                       Prompts for the four values if none are given.
  status               Show funds, riders, and active orders.
  orders               Show all orders with time, distance, and rider.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map of riders and orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  history              Show previously entered commands.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: n=start s=status o=orders r=riders m=map t=tick h=help q=quit
Use !! to repeat the previous command."""


class InputManager:
    """Parses user commands and dispatches them to the system.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for all output.
        command_history: List of commands entered by the user.
        running: False once the user has asked to quit.
    """

    def __init__(self, system, display=None, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system: The SystemManager to control.
            display: Optional DisplayManager instance.
            input_func: Optional replacement for ``input``.
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history = []
        self.running = True
        self._input = input_func or input
        self._output = output_func or print
        self._commands = {
            "start": self.handle_start,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "tick": self.handle_tick,
            "history": self.handle_history,
            "help": self.handle_help,
            "quit": self.handle_quit,
            "exit": self.handle_quit,
        }

    def out(self, text):
        """Write a line of text to the output function."""
        self._output(text)

    @staticmethod
    def parse_coordinates(text):
        """Parse and validate four integer coordinates.

        Args:
            text: String such as ``"100 200 300 400"`` or ``"100,200,300,400"``.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: If the count, type, or range of values is wrong.
        """
        tokens = [t for t in text.replace(",", " ").split() if t]
        if len(tokens) != 4:
            raise ValueError("expected 4 integers "
                             "(restaurant x y, customer x y), got %d" % len(tokens))
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError("'%s' is not an integer" % token)
            if value < 0 or value > MAP_SIZE:
                raise ValueError("coordinate %d is outside the range 0-%d"
                                 % (value, MAP_SIZE))
            values.append(value)
        return values

    def handle_start(self, args):
        """Create an order from inline arguments or interactive prompts."""
        if args:
            text = " ".join(args)
        else:
            text = self._input("Enter restaurant x y and customer x y (0-800): ")
        values = self.parse_coordinates(text)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        order, rider, new_riders = self.system.submit_order(restaurant, customer)
        waypoints = self.planner.plan_route(
            rider.position, [order.restaurant_pos, order.customer_pos])
        length = route_length(rider.position, waypoints)
        est_ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        self.out(self.display.render_assignment(
            order, rider, new_riders, waypoints, est_ticks))

    def handle_status(self, args):
        """Print the system status snapshot."""
        self.out(self.display.render_status(self.system))

    def handle_orders(self, args):
        """Print the order table."""
        self.out(self.display.render_orders(
            self.system.order_manager.order_list))

    def handle_riders(self, args):
        """Print the rider event log."""
        self.out(self.display.render_rider_log(self.system.riders))

    def handle_map(self, args):
        """Print the ASCII map with riders and active orders."""
        self.out(self.display.render_map(
            self.system.riders, self.system.order_manager.order_list))

    def handle_tick(self, args):
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer")
            if steps < 1 or steps > 500:
                raise ValueError("tick count must be between 1 and 500")
        for _ in range(steps):
            self.system.tick()
        self.out("Advanced %d tick(s); now at tick %d."
                 % (steps, self.system.current_tick))

    def handle_history(self, args):
        """Print the command history."""
        if not self.command_history:
            self.out("No commands yet.")
            return
        for index, command in enumerate(self.command_history, 1):
            self.out("%3d  %s" % (index, command))

    def handle_help(self, args):
        """Print the command help."""
        self.out(HELP_TEXT)

    def handle_quit(self, args):
        """Stop the main loop."""
        self.running = False
        self.system.running_state = False
        self.out("Goodbye.")

    def execute(self, line):
        """Parse and execute one command line.

        Args:
            line: Raw command text entered by the user.

        Raises:
            ValueError: For invalid arguments.
            DispatchError: When an order cannot be assigned.
        """
        parts = line.split()
        name = parts[0].lower()
        name = SHORTCUTS.get(name, name)
        args = parts[1:]
        handler = self._commands.get(name)
        if handler is None:
            self.out("Unknown command '%s'. Type 'help' for the list." % parts[0])
            return
        handler(args)

    def run(self):
        """Run the interactive loop until the user quits or input ends."""
        self.out("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.running and self.system.running_state:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self.out("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self.out("Repeating: %s" % line)
            self.command_history.append(line)
            try:
                self.execute(line)
            except DispatchError as exc:
                self.out("Error: %s" % exc)
            except ValueError as exc:
                self.out("Invalid input: %s" % exc)
            except Exception as exc:  # keep the simulator alive
                logger.exception("Unexpected error while running '%s'", line)
                self.out("Unexpected error (%s). System state preserved."
                         % exc.__class__.__name__)
        self.system.running_state = False
