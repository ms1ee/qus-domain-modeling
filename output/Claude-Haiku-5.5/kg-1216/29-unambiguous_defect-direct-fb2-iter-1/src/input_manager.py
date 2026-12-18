"""Command-line interaction: parsing, validation and dispatch of commands."""

import logging
import math
import re

import config
import globalvar
from display import DisplayManager
from order import OrderManager, find_best_rider_for_order
from path_planner import PathPlanner
from system import SystemManager

try:  # Enables command history and line editing where available.
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
MAX_TICKS_PER_COMMAND = 10000


class InputManager:
    """Parses user input, validates it, and dispatches to the right action."""

    def __init__(self, system, order_manager, display=None,
                 input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system (SystemManager): System resource manager.
            order_manager (OrderManager): Order manager.
            display (DisplayManager | None): Display helper.
            input_func (callable | None): Function used to read a line (default input).
            output_func (callable | None): Function used to print output (default print).
        """
        self.system = system
        self.orders = order_manager
        self.display = display or DisplayManager()
        self.input_func = input_func or input
        self.output = output_func or print
        self.planner = PathPlanner()
        self.history = []
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until the system is stopped."""
        self.output("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                self.system.stop()
                break
            try:
                self.handle_line(line)
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error handling command")
                self.output("Unexpected error; the system state has been preserved.")

    def handle_line(self, line):
        """Parse and execute one line of user input.

        Args:
            line (str): Raw input line.
        """
        text = (line or "").strip()
        if not text:
            return
        if text == "!!":
            if not self.history:
                self.output("No previous command to repeat.")
                return
            text = self.history[-1]
            self.output(f"Repeating: {text}")
        self.history.append(text)

        command, args = self.parse_command(text)
        if command is None:
            self.output(f"Unknown command '{text.split()[0]}'. Type 'help' for commands.")
            return
        self._handlers[command](args)

    @staticmethod
    def parse_command(text):
        """Split a command line into a canonical command name and arguments.

        Args:
            text (str): Stripped command line.

        Returns:
            tuple: ``(command_name | None, list_of_args)``.
        """
        parts = text.split()
        command = COMMAND_ALIASES.get(parts[0].lower())
        return command, parts[1:]

    @staticmethod
    def _split_numbers(text):
        """Split text on whitespace and commas into non-empty tokens."""
        return [t for t in re.split(r"[\s,]+", text.strip()) if t]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens (list): Tokens as strings.

        Returns:
            list: Four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: With a user-facing message for any invalid input.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for name, token in zip(COORDINATE_NAMES, tokens):
            try:
                number = int(token)
            except ValueError as exc:
                raise ValueError(f"{name} must be an integer, got '{token}'") from exc
            if not config.COORD_MIN <= number <= config.COORD_MAX:
                raise ValueError(f"{name} must be within {config.COORD_MIN}-"
                                 f"{config.COORD_MAX}, got {number}")
            values.append(number)
        return values

    @staticmethod
    def _grid_cell(point):
        """Return the (column, row) grid cell containing a point."""
        return point[0] // config.CELL_SIZE, point[1] // config.CELL_SIZE

    def cmd_start(self, args):
        """Create an order, assign it to a rider and show the route map.

        Accepts the four coordinates as arguments, or prompts for them.

        Args:
            args (list): Optional coordinate tokens.
        """
        if args:
            tokens = self._split_numbers(" ".join(args))
        else:
            tokens = self._split_numbers(self.input_func(
                "Enter restaurant x y and customer x y (0-800): "))
        try:
            values = self.parse_coordinates(tokens)
        except ValueError as exc:
            self.output(f"Input error: {exc}")
            return

        try:
            order = self.orders.create_order(*values)
        except ValueError as exc:
            self.output(f"Input error: {exc}")
            return

        recruited = self.system.ensure_capacity()
        rider = find_best_rider_for_order(order)
        if rider is None:
            self.orders.cancel_order(order)
            self.output("No rider is available and none can be recruited; order cancelled.")
            return

        self.orders.assign_order(order, rider)
        pickup_route = self.planner.plan_route(rider.position, order.res_pos) or []
        delivery_route = self.planner.plan_route(order.res_pos, order.cus_pos) or []
        route = pickup_route + delivery_route
        eta = math.ceil(len(route) / rider.speed) if route else 0

        rx, ry, cx, cy = values
        res_cell = self._grid_cell(order.res_pos)
        cus_cell = self._grid_cell(order.cus_pos)
        lines = [
            f"Order #{order.id} accepted.",
            f"  Restaurant: input ({rx},{ry}) -> grid centre {order.res_pos} "
            f"[cell col {res_cell[0]}, row {res_cell[1]}]",
            f"  Customer:   input ({cx},{cy}) -> grid centre {order.cus_pos} "
            f"[cell col {cus_cell[0]}, row {cus_cell[1]}]",
        ]
        if recruited is not None:
            lines.append(f"  New rider added: Rider {recruited.rider_id} "
                         f"(recruit cost {config.RIDER_RECRUIT_COST})")
        else:
            lines.append("  New rider added: no")
        lines.append(f"  Assigned to: Rider {rider.rider_id} (speed {rider.speed} units/tick, "
                     f"state {rider.state}, {len(rider.orders)} order(s) held)")
        lines.append(f"  Restaurant-to-customer distance: {order.distance} units; "
                     f"estimated time: {eta} tick(s)")
        self.output("\n".join(lines))
        self.output(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders(),
            route=route))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        self.output(self.display.format_status(
            self.system.funds, self.system.time, self.system.riders))

    def cmd_orders(self, _args):
        """Print the table of all orders."""
        self.output(self.display.format_orders(
            globalvar.get_value("orders", []) or []))

    def cmd_riders(self, _args):
        """Print every rider's recorded status changes."""
        self.output(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, _args):
        """Print the ASCII map with riders and active orders."""
        self.output(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args (list): Optional number of ticks.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                self.output(f"Input error: tick count must be an integer, got '{args[0]}'")
                return
            if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
                self.output(f"Input error: tick count must be 1-{MAX_TICKS_PER_COMMAND}")
                return
        completed = self.system.tick(steps)
        done = ", ".join(f"#{o.id}" for o in completed) or "none"
        self.output(f"Time is now {self.system.time}. Orders completed: {done}. "
                    f"Funds: {self.system.funds}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file.

        Args:
            args (list): Optional file path.
        """
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            written = self.system.save_state(path)
        except OSError as exc:
            self.output(f"Could not save state to '{path}': {exc}")
            return
        self.output(f"State saved to {written}.")

    def cmd_help(self, _args):
        """Print the help text."""
        self.output(self.display.format_help())

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        self.output("Goodbye.")
