"""Command parsing, input validation, history and command dispatch."""

import logging
import math
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.input")

COORD_MIN = 0
COORD_MAX = 800
MAX_TICKS_PER_COMMAND = 10000
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Dispatch an order (restaurant then customer, 0-800)
  status   (s)          Show funds, riders and their orders
  orders   (o)          Show details of all orders
  riders   (r)          Show every rider status change
  map      (m)          Show the ASCII map
  tick [n] (t)          Advance the simulation by n ticks (default 1)
  history  (hist)       Show command history
  !!                    Repeat the last command
  help     (h, ?)       Show this help
  quit     (q, exit)    Save state and exit"""

ALIASES: Dict[str, str] = {
    "a": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
    "hist": "history",
}


class InputManager:
    """Reads user commands, validates them and invokes the matching action.

    Attributes:
        system: The SystemManager being controlled.
        display: The DisplayManager used for output.
        history: Every accepted command line, in order.
    """

    def __init__(
        self,
        system,
        display: DisplayManager,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Function used to read lines (defaults to ``input``).
            output_func: Function used to print lines (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.planner = PathPlanner()
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.history: List[str] = []
        self.last_command: Optional[str] = None
        self._commands: Dict[str, Callable[[List[str]], None]] = {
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

    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        self._out(HELP_TEXT)
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._out("")
                self.cmd_quit([])
                break
            self.handle_line(line)

    def handle_line(self, line: str) -> None:
        """Parse and execute one command line, reporting any error."""
        text = (line or "").strip()
        if not text:
            return
        if text == "!!":
            if self.last_command is None:
                self._out("No previous command to repeat.")
                return
            text = self.last_command
            self._out(f"Repeating: {text}")
        self.history.append(text)
        self.last_command = text

        parts = text.split()
        name = ALIASES.get(parts[0].lower(), parts[0].lower())
        args = parts[1:]
        handler = self._commands.get(name)
        if handler is None:
            self._out(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            logger.exception("Command '%s' failed", text)
            self._out(f"Error while executing '{name}': {exc}")

    def cmd_start(self, args: List[str]) -> None:
        """Dispatch a new order and show its assignment and route map."""
        coords = self._read_coordinates(args)
        if coords is None:
            return
        rx, ry, cx, cy = coords
        order, rider, added = self.system.dispatch_order((rx, ry), (cx, cy))
        self._out(f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        self._out(f"Customer grid point: ({order.customer_x}, {order.customer_y})")
        self._out(f"New rider added: {'yes' if added else 'no'}")
        if rider is None:
            self._out(f"No rider available. Order #{order.id} is queued (funds: {self.system.funds}).")
            return
        start = (rider.x, rider.y)
        waypoints = self.planner.build_route(start, [order.restaurant_pos, order.customer_pos])
        length = self.planner.route_length(start, waypoints)
        eta = math.ceil(length / rider.speed)
        self._out(
            f"Order #{order.id} assigned to rider #{rider.rider_id} | "
            f"speed {rider.speed} units/tick | route {length:.0f} units | est. {eta} ticks"
        )
        self._out(self.display.render_map([start] + waypoints))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self._out(self.display.render_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self._out(self.display.render_orders(self.system.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded rider status change."""
        self._out(self.display.render_rider_history())

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map of riders and orders."""
        self._out(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._out(f"Tick count must be an integer, got '{args[0]}'.")
                return
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                self._out(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
                return
        for _ in range(count):
            for entry in self.system.tick():
                self._out(DisplayManager.format_event(entry))
        self._out(f"Simulation at tick {self.system.current_tick}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.history:
            self._out("No commands entered yet.")
            return
        for index, command in enumerate(self.history, start=1):
            self._out(f"{index:>4}  {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help text."""
        self._out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Save the system state and stop the main loop."""
        try:
            path = self.system.save_state()
            self._out(f"State saved to {path}.")
        except OSError as exc:
            logger.warning("Could not save state: %s", exc)
            self._out(f"Warning: could not save state ({exc}).")
        self.system.is_running = False
        self._out("Goodbye.")

    def _read_coordinates(self, args: List[str]) -> Optional[List[int]]:
        """Obtain and validate four coordinates from arguments or prompts.

        Returns:
            A list ``[rx, ry, cx, cy]`` of integers, or None on invalid input.
        """
        if args:
            if len(args) != 4:
                self._out("Expected 4 integers: restaurant x, restaurant y, customer x, customer y.")
                return None
            raw = args
        else:
            raw = [self.input_func(f"{label} (0-{COORD_MAX}): ").strip() for label in COORD_LABELS]

        values: List[int] = []
        for label, token in zip(COORD_LABELS, raw):
            try:
                value = int(token)
            except ValueError:
                self._out(f"Invalid {label}: '{token}' is not an integer.")
                return None
            if not COORD_MIN <= value <= COORD_MAX:
                self._out(f"Invalid {label}: {value} is outside the range {COORD_MIN}-{COORD_MAX}.")
                return None
            values.append(value)
        return values

    def _out(self, message: str) -> None:
        """Send a line to the configured output function."""
        self.output_func(message)
