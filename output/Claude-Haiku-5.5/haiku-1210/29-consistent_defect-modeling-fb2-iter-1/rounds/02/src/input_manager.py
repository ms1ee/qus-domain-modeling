"""Command parsing, validation and the interactive command loop."""

import logging
import math

from display import DisplayManager
from path_planner import PathPlanner
from persistence import save_state

logger = logging.getLogger(__name__)

try:  # Enables line editing and history on supported platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

MAX_INPUT_COORD = 1000
DEFAULT_SAVE_PATH = "simulation_state.json"


class InputManager:
    """Parse user commands and dispatch them to the simulator.

    Attributes:
        commandHistory: All non-empty command lines entered so far.
        system: The SystemManager being controlled.
        order_manager: The OrderManager handling orders.
        display: DisplayManager used for output.
        planner: PathPlanner used for route estimates.
        save_path: File used by the ``save`` command.
    """

    ALIASES = {
        "n": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
    }

    def __init__(self, system, order_manager, display=None, planner=None,
                 save_path=DEFAULT_SAVE_PATH):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: Optional DisplayManager.
            planner: Optional PathPlanner.
            save_path: Destination for the ``save`` command.
        """
        self.commandHistory = []
        self.system = system
        self.order_manager = order_manager
        self.display = display or DisplayManager()
        self.planner = planner or PathPlanner()
        self.save_path = save_path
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

    def parse_command(self, line):
        """Split a command line into a canonical name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple ``(command_name, arguments)``.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return self.ALIASES.get(name, name), parts[1:]

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: List of string tokens.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("Expected 4 coordinates: restaurant_x "
                             "restaurant_y customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError("'{}' is not an integer".format(token))
            if not 0 <= value <= MAX_INPUT_COORD:
                raise ValueError("Coordinate {} is out of range 0-{}".format(
                    value, MAX_INPUT_COORD))
            values.append(value)
        return values

    def execute(self, line, input_func=input):
        """Execute a single command line.

        Args:
            line: Raw command text.
            input_func: Function used to request extra input.
        """
        name, args = self.parse_command(line)
        if not name:
            return
        handler = self._handlers.get(name)
        if handler is None:
            print("Unknown command '{}'. Type 'help' for a list.".format(name))
            return
        if name == "start":
            handler(args, input_func)
        else:
            handler(args)

    def run(self, input_func=input):
        """Run the interactive loop until quit or end of input.

        Args:
            input_func: Function used to read lines (injectable for tests).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.isRunning:
            try:
                line = input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.commandHistory.append(line)
            try:
                self.execute(line, input_func)
            except Exception as exc:  # keep the simulator alive on errors
                logger.debug("Command failed", exc_info=True)
                print("Error: {}".format(exc))
        print("Goodbye.")

    def cmd_start(self, args, input_func=input):
        """Create an order from four coordinates and show its route.

        Args:
            args: Optional coordinate tokens.
            input_func: Function used to prompt for coordinates.
        """
        tokens = args
        if len(tokens) != 4:
            print("Enter: restaurant_x restaurant_y customer_x customer_y "
                  "(integers 0-1000)")
            tokens = input_func("coords> ").split()
        values = self.parse_coordinates(tokens)
        order, rider, new_rider = self.order_manager.submit_order(
            self.system, (values[0], values[1]), (values[2], values[3]))

        print("Order {} created.".format(order.id))
        print("Restaurant grid position: ({}, {})".format(*order.res_pos))
        print("Customer grid position: ({}, {})".format(*order.cus_pos))
        print("New rider added: {}".format(
            "yes (rider {})".format(rider.rider_id)
            if new_rider and rider else "no"))
        if rider is None:
            print("No rider available. Order is pending (funds: {}).".format(
                self.system.funds))
            return

        route = self.planner.build_order_route(
            (rider.x, rider.y), order.res_pos, order.cus_pos)
        length = self.planner.route_length(route)
        ticks = self.planner.estimate_ticks(route, rider.speed)
        print("Assigned rider: {} | speed {} units/tick".format(
            rider.rider_id, rider.speed))
        print("Route length: {} units | estimated time: {} ticks".format(
            length, ticks))
        print(self.display.render_map(self.system, self.order_manager, route))

    def cmd_status(self, args):
        """Print the system status snapshot.

        Args:
            args: Unused.
        """
        print(self.display.status_text(self.system))

    def cmd_orders(self, args):
        """Print details for every order.

        Args:
            args: Unused.
        """
        print(self.display.orders_text(self.order_manager))

    def cmd_riders(self, args):
        """Print the rider status change log.

        Args:
            args: Unused.
        """
        print(self.display.riders_text(self.system))

    def cmd_map(self, args):
        """Print the ASCII map.

        Args:
            args: Unused.
        """
        print(self.display.render_map(self.system, self.order_manager))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (positive integer).

        Raises:
            ValueError: If the tick count is invalid.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("Tick count must be an integer")
            if count <= 0 or count > 100000:
                raise ValueError("Tick count must be between 1 and 100000")
        for _ in range(count):
            self.system.tick()
            self.order_manager.process_pending(self.system)
        print("Advanced {} tick(s). Current tick: {} | funds: {}".format(
            count, self.system.currentTick, self.system.funds))

    def cmd_save(self, args):
        """Save state to JSON.

        Args:
            args: Optional file path override.
        """
        path = args[0] if args else self.save_path
        save_state(self.system, self.order_manager, path)
        print("State saved to {}".format(path))

    def cmd_history(self, args):
        """Print previously entered commands.

        Args:
            args: Unused.
        """
        if not self.commandHistory:
            print("No commands yet.")
            return
        for index, line in enumerate(self.commandHistory, start=1):
            print("{:>3}  {}".format(index, line))

    def cmd_help(self, args):
        """Print the list of available commands.

        Args:
            args: Unused.
        """
        print("Commands:")
        print("  start (n)  x1 y1 x2 y2  - create order (restaurant, customer)")
        print("  status (s)              - system funds and rider snapshot")
        print("  orders (o)              - all order details")
        print("  riders (r)              - rider status change log")
        print("  map (m)                 - ASCII map")
        print("  tick (t) [n]            - advance simulation by n ticks")
        print("  save (w) [path]         - save state to JSON")
        print("  history                 - show command history")
        print("  help (h, ?)             - show this help")
        print("  quit (q) / exit         - leave the program")

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Unused.
        """
        self.system.isRunning = False
