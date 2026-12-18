"""Command parsing, shortcuts, history, and the interactive command loop."""

import logging
import math

from order_model import STATUS_CANCELLED
from path_planner import COORD_MAX, COORD_MIN, PathPlanner

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 1000
DEFAULT_SAVE_PATH = "simulation_state.json"

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for coordinates when none are given.
  status (st)          Funds, riders and their states.
  orders (o)           Table of all orders.
  riders (r)           Event log for every rider.
  map (m)              ASCII map with riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [path] (sv)     Save state to JSON (default simulation_state.json).
  history (hist)       Show command history.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
Shortcuts: '!!' repeats the last command, '!n' repeats history entry n."""


class InputManager:
    """Parses user commands and dispatches them to the simulation."""

    def __init__(self, system, order_manager, display):
        """Create the input manager.

        Args:
            system: The :class:`SystemManager`.
            order_manager: The :class:`OrderManager`.
            display: The :class:`DisplayManager`.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history = []
        self._input_func = input
        self._commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }

    @staticmethod
    def parse_coordinates(tokens):
        """Parse and validate four integer coordinates.

        Args:
            tokens: Sequence of four strings.

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer input, or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs exactly four integers: "
                "restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer")
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def _resolve_history(self, line):
        """Expand ``!!`` and ``!n`` shortcuts into a stored command line."""
        if line == "!!":
            if not self.command_history:
                raise ValueError("no command in history")
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return line

    def handle_line(self, raw_line):
        """Process one command line.

        Args:
            raw_line: Text entered by the user.

        Returns:
            False when the program should exit, otherwise True.
        """
        try:
            line = self._resolve_history(raw_line.strip())
        except ValueError as exc:
            print(f"Error: {exc}")
            return True
        if not line:
            return True

        self.command_history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)

        if name in ("quit", "exit"):
            print("Goodbye.")
            self.system.stop()
            return False

        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return True

        try:
            handler(tokens[1:])
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception:
            logger.exception("Unexpected error while running '%s'", name)
            print("Unexpected internal error; system state preserved. See log for details.")
        self._report_inconsistencies()
        return True

    def run(self):
        """Run the interactive command loop until quit or end of input.

        Each accepted command is one iteration of the main loop; simulated time
        advances one unit per tick (see the ``tick`` command).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not self.handle_line(line):
                break
        self.system.stop()

    def _report_inconsistencies(self):
        """Print and log any detected state inconsistencies."""
        for issue in self.system.check_consistency():
            logger.warning("Consistency check: %s", issue)
            print(f"Warning: {issue}")

    def cmd_start(self, args):
        """Create an order, assign a rider, and show the planned route."""
        if not args:
            args = self._input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.parse_coordinates(args)

        riders_before = len(self.system.riders)
        order = self.order_manager.create_order(coords)
        rider = self.order_manager.dispatch(order, self.system)
        if rider is None:
            order.cancel()
            print("No rider could be assigned; the order has been cancelled.")
            return
        new_rider = len(self.system.riders) > riders_before

        start = rider.position()
        to_restaurant = PathPlanner.plan_route(start, order.restaurant_pos)
        to_customer = PathPlanner.plan_route(order.restaurant_pos, order.customer_pos)
        route = [start] + to_restaurant + to_customer
        length = PathPlanner.route_length(start, to_restaurant + to_customer)
        ticks = math.ceil(length / rider.speed) if rider.speed else 0

        print(f"Order #{order.id} accepted.")
        print(f"  Input coordinates   : {coords}")
        print(f"  Restaurant grid pos : ({order.restaurant_x}, {order.restaurant_y}) "
              f"cell {PathPlanner.cell_index(order.restaurant_x, order.restaurant_y)}")
        print(f"  Customer grid pos   : ({order.customer_x}, {order.customer_y}) "
              f"cell {PathPlanner.cell_index(order.customer_x, order.customer_y)}")
        if new_rider:
            print(f"  New rider added     : yes, rider #{self.system.rider_id_counter}")
        else:
            print("  New rider added     : no")
        print(f"  Assigned rider      : #{rider.rider_id} at {start}, "
              f"speed {rider.speed} units/tick, orders on rider {len(rider.orders)}")
        print(f"  Estimated route     : {length} units, about {ticks} tick(s)")
        print(self.display.render_map(riders=[rider], orders=[order], routes=[route]))

    def cmd_status(self, args):
        """Show funds, rider count, and each rider's state and orders."""
        print(self.display.status_text(self.system))

    def cmd_orders(self, args):
        """Show the table of all orders."""
        print(self.display.orders_text(self.order_manager.orders))

    def cmd_riders(self, args):
        """Show the status-change log of every rider."""
        print(self.display.riders_text(self.system.riders))

    def cmd_map(self, args):
        """Show the full ASCII map with all riders and orders."""
        active = [o for o in self.order_manager.orders if o.status != STATUS_CANCELLED]
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Simulated time: {self.system.simulated_time}")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path, self.order_manager.orders)
        except OSError as exc:
            raise ValueError(f"could not write '{path}': {exc}")
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Print the numbered command history."""
        if not self.command_history:
            print("(history is empty)")
            return
        for index, line in enumerate(self.command_history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)
