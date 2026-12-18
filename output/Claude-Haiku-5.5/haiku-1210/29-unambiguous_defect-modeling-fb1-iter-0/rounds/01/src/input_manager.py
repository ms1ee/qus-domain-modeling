"""Command parsing, validation and the interactive command loop."""

import logging
import math

from display import DisplayManager
from globalvar import get_value
from order_model import GRID_SIZE
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "k": "tick",
    "v": "save",
    "h": "help",
    "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for coordinates if none are given.
  status               Show funds, time and every rider's state.
  orders               Show all orders with timing and assignment data.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [path]          Save the system state to a JSON file.
  history              Show previously entered commands.
  help                 Show this help text.
  quit | exit          Leave the program.
Shortcuts: s=start t=status o=orders r=riders m=map k=tick v=save h=help q=quit
Use !! to repeat the previous command."""


class InputManager:
    """Parses user commands and dispatches them to the system.

    Attributes:
        system: The ``SystemManager`` being controlled.
        display (DisplayManager): Renderer for maps and reports.
        planner (PathPlanner): Used to estimate routes for new orders.
        command_history (list[str]): Commands entered so far.
    """

    def __init__(self, system=None, display=None, input_func=None, output_func=None):
        """Create the command manager.

        Args:
            system: ``SystemManager``; defaults to the globally stored one.
            display: ``DisplayManager`` instance.
            input_func: Callable used to read a line (defaults to ``input``).
            output_func: Callable used to print output (defaults to ``print``).
        """
        self.system = system if system is not None else get_value("system")
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history = []
        self._input = input_func or input
        self._output = output_func or print
        self._handlers = {
            "start": self.handle_start,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "tick": self.handle_tick,
            "save": self.handle_save,
            "history": self.handle_history,
            "help": self.handle_help,
            "quit": self.handle_quit,
            "exit": self.handle_quit,
        }

    def parse_command(self, line: str):
        """Split a raw input line into a command name and arguments.

        Args:
            line: Raw text entered by the user.

        Returns:
            Tuple ``(name, args, text)`` where ``text`` is the resolved command
            line to record in history.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        text = line.strip()
        if text == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            text = self.command_history[-1]
        parts = text.split()
        name = parts[0].lower()
        name = SHORTCUTS.get(name, name)
        return name, parts[1:], text

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Convert text tokens to four validated integer coordinates.

        Args:
            tokens: Iterable of string tokens (commas are accepted as separators).

        Returns:
            List of four integers in ``[0, 800]``.

        Raises:
            ValueError: On wrong count, non-integer input or out-of-range values.
        """
        values = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.")
        if len(values) != 4:
            raise ValueError("Expected 4 integers: restaurant_x restaurant_y customer_x customer_y.")
        for value in values:
            if not 0 <= value <= GRID_SIZE:
                raise ValueError(f"Coordinate {value} is out of range 0-{GRID_SIZE}.")
        return values

    def _prompt(self, message: str) -> str:
        """Read a line of input using the configured input function."""
        return self._input(message)

    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        self._output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("food> ")
            except (EOFError, KeyboardInterrupt):
                self._output("")
                break
            if not line or not line.strip():
                continue
            try:
                name, args, text = self.parse_command(line)
            except ValueError as exc:
                self._output(f"Error: {exc}")
                continue
            handler = self._handlers.get(name)
            if handler is None:
                self._output(f"Unknown command '{name}'. Type 'help' for commands.")
                continue
            self.command_history.append(text)
            try:
                handler(args)
            except ValueError as exc:
                self._output(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected error executing '%s'", name)
                self._output("An unexpected error occurred; the system state was preserved.")

    def handle_start(self, args) -> None:
        """Create an order, dispatch it and show the assignment with its route map."""
        if args:
            tokens = args
        else:
            tokens = self._prompt("Enter restaurant x y and customer x y (0-800): ")
            tokens = tokens.replace(",", " ").split()
        values = self.parse_coordinates(tokens)
        manager = self.system.order_manager
        order = manager.create_order(values)
        rider, is_new = manager.dispatch(order)
        if rider is None:
            self._output("No rider is available for this order. Try again later.")
            return
        stops = [order.res_pos, order.cus_pos]
        route = self.planner.route_points(rider.position, stops)
        length = self.planner.route_length(route)
        est_ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        self._output(f"Order {order.id} accepted.")
        self._output(f"  Restaurant grid position : {order.res_pos}")
        self._output(f"  Customer grid position   : {order.cus_pos}")
        self._output(f"  New rider added          : {'yes' if is_new else 'no'}")
        self._output(f"  Assigned rider           : {rider.rider_id}")
        self._output(f"  Rider speed              : {rider.speed} units/tick")
        self._output(f"  Route length             : {length} units")
        self._output(f"  Estimated time           : {est_ticks} ticks")
        self._output(self.display.render_map(
            riders=[rider], orders=self.system.order_manager.active_orders(), route=route))

    def handle_status(self, args) -> None:
        """Show the system status snapshot."""
        self._output(self.display.render_status(self.system))

    def handle_orders(self, args) -> None:
        """Show details for every order."""
        self._output(self.display.render_orders(self.system.order_manager.orders))

    def handle_riders(self, args) -> None:
        """Show the recorded status-change log of all riders."""
        self._output(self.display.render_rider_log(self.system.riders))

    def handle_map(self, args) -> None:
        """Show the ASCII map."""
        self._output(self.display.render_map(
            riders=self.system.riders, orders=self.system.order_manager.active_orders()))

    def handle_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count.")
        if not 1 <= count <= 10000:
            raise ValueError("Tick count must be between 1 and 10000.")
        for _ in range(count):
            self.system.tick()
        self._output(f"Advanced {count} tick(s). Time={self.system.simulated_time}, "
                     f"funds={self.system.funds}.")

    def handle_save(self, args) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"Cannot write '{path}': {exc}")
        self._output(f"State saved to {path}.")

    def handle_history(self, args) -> None:
        """List previously entered commands."""
        if not self.command_history:
            self._output("No commands in history.")
            return
        for index, text in enumerate(self.command_history, start=1):
            self._output(f"{index:>4}  {text}")

    def handle_help(self, args) -> None:
        """Show the help text."""
        self._output(HELP_TEXT)

    def handle_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()
        self._output("Goodbye.")
