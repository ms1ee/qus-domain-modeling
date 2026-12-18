"""Command parsing, validation, history and the interactive command loop."""

import logging
import math

from display import DisplayManager
from order_model import MAP_LIMIT
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "wait",
    "h": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer coordinates, 0-800)
  status               Show funds and rider status
  orders               Show all orders
  riders               Show rider status change logs
  map                  Show the ASCII map
  wait [n]             Advance the simulation by n ticks (default 1)
  history              Show command history
  help                 Show this help
  quit / exit          Save state and exit
Shortcuts: s, st, o, r, m, w, h, q, x. History: !! (last), !n (n-th command)."""


class InputManager:
    """Parse and execute user commands.

    Attributes:
        system (SystemManager): The simulation being controlled.
        display (DisplayManager): Renderer for output.
        command_history (list[str]): Commands entered so far.
    """

    def __init__(self, system, display=None, input_func=input, output_func=print):
        """Create an input manager.

        Args:
            system (SystemManager): The simulation to control.
            display (DisplayManager | None): Renderer; created if None.
            input_func (callable): Function used to read lines.
            output_func (callable): Function used to print output.
        """
        self.system = system
        self.display = display if display is not None else DisplayManager(system.grid_map)
        self.command_history = []
        self._input = input_func
        self._output = output_func

    def _print(self, text):
        """Write text to the output function.

        Args:
            text (str): Text to print.

        Returns:
            None
        """
        self._output(text)

    @staticmethod
    def parse_command(line):
        """Split a command line into a name and arguments.

        Args:
            line (str): Raw input line.

        Returns:
            tuple[str, list[str]]: Lower-cased command name and argument tokens.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        return name, tokens[1:]

    @staticmethod
    def validate_coordinates(tokens, limit=MAP_LIMIT):
        """Validate four order coordinates.

        Args:
            tokens (list[str]): Raw tokens for restaurant and customer coordinates.
            limit (int): Maximum allowed coordinate value.

        Returns:
            list[int]: Validated integer coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("Expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError("'%s' is not an integer" % token)
            if not 0 <= value <= limit:
                raise ValueError("Coordinate %d out of range 0-%d" % (value, limit))
            values.append(value)
        return values

    def _expand_history(self, line):
        """Expand history references such as ``!!`` or ``!3``.

        Args:
            line (str): Input beginning with ``!``.

        Returns:
            str | None: The expanded command, or None if it cannot be resolved.
        """
        reference = line[1:].strip()
        if not self.command_history:
            self._print("No command history available.")
            return None
        if reference == "!":
            return self.command_history[-1]
        if reference.isdigit():
            index = int(reference)
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
        self._print("Invalid history reference: %s" % line)
        return None

    def run(self):
        """Run the interactive command loop until the system stops.

        Returns:
            None
        """
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self._cmd_quit([])
                break
            line = line.strip()
            if not line:
                continue
            if line.startswith("!"):
                line = self._expand_history(line)
                if line is None:
                    continue
                self._print("Repeating: %s" % line)
            self.command_history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # Error recovery keeps the loop alive.
                logger.exception("Command failed: %s", line)
                self._print("Error: %s" % exc)

    def execute(self, line):
        """Dispatch a single command line.

        Args:
            line (str): The command line.

        Returns:
            bool: False if the command was unknown, True otherwise.
        """
        name, args = self.parse_command(line)
        handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }
        handler = handlers.get(name)
        if handler is None:
            self._print("Unknown command '%s'. Type 'help' for commands." % name)
            return False
        handler(args)
        return True

    def _plan_preview(self, rider, order):
        """Compute the planned route for an order assigned to a rider.

        Args:
            rider (Rider): The assigned rider.
            order (Order): The order.

        Returns:
            tuple[list[tuple[int, int]], int, int]: Route waypoints, total
            length and estimated ticks.
        """
        planner = self.system.planner
        start = (rider.x, rider.y)
        first = planner.find_path(start, planner.access_points(order.res_pos)) or []
        middle = first[-1] if first else start
        second = planner.find_path(middle, planner.access_points(order.cus_pos)) or []
        route = first + second
        length = PathPlanner.path_length(start, route)
        ticks = math.ceil(length / rider.speed) if rider.speed else 0
        return route, length, ticks

    def _cmd_start(self, args):
        """Handle the ``start`` command: create and dispatch an order.

        Args:
            args (list[str]): Optional four coordinate tokens.

        Returns:
            None
        """
        tokens = list(args)
        if not tokens:
            tokens = self._input("Enter restaurant_x restaurant_y customer_x "
                                 "customer_y: ").split()
        try:
            coords = self.validate_coordinates(tokens)
        except ValueError as exc:
            self._print("Input error: %s" % exc)
            return
        order_manager = self.system.order_manager
        order = order_manager.create_order(coords)
        rider, is_new = self.system.assign_order(order)
        if rider is None:
            order_manager.cancel_order(order)
            self._print("No rider available: insufficient funds or rider capacity.")
            return
        route, length, ticks = self._plan_preview(rider, order)
        self._print("Order #%d accepted at tick %d." % (order.id, order.start_time))
        self._print("Restaurant grid center: (%d,%d)  Customer grid center: (%d,%d)" % (
            order.restaurant_x, order.restaurant_y, order.customer_x, order.customer_y))
        if is_new:
            self._print("A new rider was recruited (cost %d)." % self.system.recruitment_cost)
        else:
            self._print("No new rider was recruited.")
        self._print("Assigned rider #%d at (%d,%d), speed %d units/tick." % (
            rider.rider_id, rider.x, rider.y, rider.speed))
        note = ""
        if len(rider.orders) > 1:
            note = " (estimate excludes %d queued order(s))" % (len(rider.orders) - 1)
        self._print("Estimated route length %d units, about %d tick(s)%s." % (
            length, ticks, note))
        self._print(self.display.render_map(self.system.riders,
                                            order_manager.order_list, route))

    def _cmd_status(self, args):
        """Handle the ``status`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self._print(self.display.render_status(self.system))

    def _cmd_orders(self, args):
        """Handle the ``orders`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self._print(self.display.render_orders(self.system.order_manager.order_list))

    def _cmd_riders(self, args):
        """Handle the ``riders`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self._print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Handle the ``map`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self._print(self.display.render_map(self.system.riders,
                                            self.system.order_manager.order_list))

    def _cmd_wait(self, args):
        """Handle the ``wait`` command by advancing simulated time.

        Args:
            args (list[str]): Optional number of ticks (1-1000).

        Returns:
            None
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print("Input error: '%s' is not an integer" % args[0])
                return
        if not 1 <= count <= 1000:
            self._print("Input error: tick count must be between 1 and 1000")
            return
        before = {o.id for o in self.system.order_manager.completed_orders()}
        for _ in range(count):
            self.system.step()
        after = self.system.order_manager.completed_orders()
        for order in after:
            if order.id not in before:
                self._print("Order #%d delivered at tick %s (time %s, distance %d)." % (
                    order.id, order.completion_time, order.time_taken, order.distance))
        self._print("Advanced %d tick(s); current tick %d." % (count, self.system.tick))

    def _cmd_history(self, args):
        """Handle the ``history`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        if not self.command_history:
            self._print("No command history.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print("%3d  %s" % (index, command))

    def _cmd_help(self, args):
        """Handle the ``help`` command.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Handle ``quit``/``exit``: persist state and stop the loop.

        Args:
            args (list[str]): Ignored.

        Returns:
            None
        """
        self.system.stop()
        path = self.system.config.get("state_file")
        if path:
            try:
                self.system.export_state(path)
                self._print("State saved to %s." % path)
            except OSError as exc:
                logger.error("Failed to save state: %s", exc)
                self._print("Warning: could not save state: %s" % exc)
        self._print("Goodbye.")
