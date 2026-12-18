"""Command parsing, validation and the interactive simulation loop.

Each iteration of the main loop processes one command line and then
advances simulated time by one tick. Pressing Enter on an empty line only
advances time.
"""

import logging
import math
import re

from display import DisplayManager  # noqa: F401 - used for type reference
from grid_map import MAX_COORDINATE, cell_index
from path_planner import PathPlanner

logger = logging.getLogger("fooddispatch.input")

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "v": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant, then customer); shortcut n
  status               Show funds, riders and their orders;      shortcut s
  orders               Show all order details;                   shortcut o
  riders               Show every rider status change;           shortcut r
  map                  Show the ASCII map;                       shortcut m
  save [path]          Save state as JSON;                       shortcut v
  history              Show command history
  !!                   Repeat the previous command
  help                 Show this help;                           shortcut h
  quit / exit          Leave the program;                        shortcut q/x
Coordinates are integers in 0-800. Empty input advances time by one tick."""


class InputManager:
    """Parses user commands and drives the main simulation loop."""

    def __init__(self, system, display, input_func=input, output=print):
        """Create an input manager.

        Args:
            system: The ``SystemManager`` to control.
            display: The ``DisplayManager`` used for output.
            input_func: Callable used to read a line (injectable for tests).
            output: Callable used to print text (injectable for tests).
        """
        self.system = system
        self.display = display
        self.planner = PathPlanner(system.grid_map)
        self.command_history = []
        self.max_coordinate = MAX_COORDINATE
        self._input = input_func
        self._output = output

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: List of strings ``[rx, ry, cx, cy]``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected four integers: restaurant_x restaurant_y "
                "customer_x customer_y.")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not 0 <= value <= self.max_coordinate:
                raise ValueError(
                    f"Coordinate {value} is out of range "
                    f"0-{self.max_coordinate}.")
            values.append(value)
        return values

    def execute(self, line):
        """Execute one command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            False if the program should exit, otherwise True.
        """
        text = line.strip()
        if not text:
            return True
        if text == "!!":
            if not self.command_history:
                self._output("No previous command.")
                return True
            text = self.command_history[-1]
            self._output(f"Repeating: {text}")

        self.command_history.append(text)
        tokens = re.split(r"[\s,\[\]]+", text)
        tokens = [t for t in tokens if t]
        name = tokens[0].lower()
        args = tokens[1:]
        name = SHORTCUTS.get(name, name)

        if name == "start":
            self._cmd_start(args)
        elif name == "status":
            self._output(self.display.format_status())
        elif name == "orders":
            self._output(self.display.format_orders())
        elif name == "riders":
            self._output(self.display.format_riders())
        elif name == "map":
            self._output(self.display.render_map())
        elif name == "save":
            self._cmd_save(args)
        elif name == "history":
            for index, item in enumerate(self.command_history, start=1):
                self._output(f"{index:>3}  {item}")
        elif name == "help":
            self._output(HELP_TEXT)
        elif name in ("quit", "exit"):
            return False
        else:
            self._output(f"Unknown command '{tokens[0]}'. Type 'help'.")
        return True

    def _cmd_start(self, args):
        """Create an order, dispatch it and print the assignment summary.

        Args:
            args: Coordinate tokens; prompts for them if not supplied.
        """
        if not args:
            prompt = ("Enter restaurant_x restaurant_y customer_x "
                      "customer_y: ")
            args = re.split(r"[\s,\[\]]+", self._input(prompt).strip())
            args = [a for a in args if a]
        try:
            rx, ry, cx, cy = self.parse_coordinates(args)
        except ValueError as exc:
            self._output(f"Input error: {exc}")
            return

        manager = self.system.order_manager
        order = manager.create_order(rx, ry, cx, cy)
        rider, new_rider = manager.dispatch_order(order)

        self._output(f"Order {order.id} created at tick {order.start_time}.")
        self._output(
            f"Restaurant: input ({rx}, {ry}) -> location {order.res_pos} "
            f"grid cell {cell_index(*order.res_pos)}")
        self._output(
            f"Customer:   input ({cx}, {cy}) -> location {order.cus_pos} "
            f"grid cell {cell_index(*order.cus_pos)}")
        self._output(f"New rider recruited: {'yes' if new_rider else 'no'}")

        if rider is None:
            self._output("No rider available. The order is queued.")
            return

        start = rider.position
        route = self.planner.plan_route(start,
                                        [order.res_pos, order.cus_pos])
        length = PathPlanner.path_length(start, route)
        eta = math.ceil(length / rider.speed) if length else 0
        self._output(
            f"Assigned to rider {rider.rider_id} at {start}, "
            f"speed {rider.speed} units/tick.")
        self._output(f"Route length {length} units, estimated {eta} ticks.")
        self._output(self.display.render_map(route=[start] + route))

    def _cmd_save(self, args):
        """Save the system state to a JSON file.

        Args:
            args: Optional list whose first element is the output path.
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
            self._output(f"State saved to {path}.")
        except OSError as exc:
            self._output(f"Could not save state: {exc}")

    def run(self):
        """Run the interactive main loop until the user quits.

        Each iteration reads one command, executes it and then advances the
        simulated clock by one tick.
        """
        try:
            import readline  # noqa: F401 - enables line editing and history
        except ImportError:
            pass
        self._output("Food Delivery Dispatch Simulator. Type 'help'.")
        while self.system.is_running:
            prompt = f"tick {self.system.current_tick}> "
            try:
                line = self._input(prompt)
            except (EOFError, KeyboardInterrupt):
                self._output("")
                break
            try:
                keep_running = self.execute(line)
            except Exception:  # noqa: BLE001 - recover from bad state
                logger.exception("command failed: %r", line)
                self._output("An unexpected error occurred; state kept.")
                keep_running = True
            if not keep_running:
                self.system.is_running = False
                break
            try:
                self.system.advance_tick()
            except Exception:  # noqa: BLE001
                logger.exception("tick failed")
                self._output("Tick processing error; continuing.")
        self._output("Goodbye.")
