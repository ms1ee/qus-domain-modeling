"""Command parsing, input validation, and the interactive command loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from order import OrderManager
from order_model import MAP_SIZE
from path_planner import PathPlanner
from system import SystemManager

LOGGER = logging.getLogger(__name__)

COMMAND_ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y; 0-800)
  status               Show funds, riders, states, and order lists
  orders               Show details for all orders
  riders               Show every recorded rider status change
  map                  Show the ASCII map with riders and orders
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save the system state to a JSON file
  history              Show command history
  !!  / !n             Repeat the last command / the n-th command in history
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s, st, o, r, m, t, h, q, x"""


class InputManager:
    """Parses and executes user commands for the dispatch simulator.

    Attributes:
        system: The SystemManager controlling funds, riders, and time.
        order_manager: The OrderManager handling orders.
        display: The DisplayManager used for output rendering.
        planner: The PathPlanner used for route previews.
        command_history: Every command entered, in order.
    """

    def __init__(
        self,
        system: SystemManager,
        order_manager: OrderManager,
        display: DisplayManager,
        reader: Callable[[str], str] = input,
        writer: Callable[..., None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            reader: Function used to read a line of input.
            writer: Function used to print output.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.planner = PathPlanner()
        self.reader = reader
        self.writer = writer
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive command loop until the user quits."""
        self.writer("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.writer("")
                break
            line = line.strip()
            if not line:
                continue
            try:
                command = self._resolve_history(line)
            except ValueError as exc:
                self.writer(f"Error: {exc}")
                continue
            self.command_history.append(command)
            try:
                self.execute(command)
            except Exception as exc:  # Graceful recovery for any unexpected error.
                LOGGER.exception("Command failed: %s", command)
                self.writer(f"Error: command failed ({exc}). System state preserved.")
        self.system.set_running(False)

    def execute(self, line: str) -> None:
        """Parse and execute a single command line.

        Args:
            line: The raw command text.
        """
        parts = line.split()
        if not parts:
            return
        name = parts[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self.writer(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        handler(parts[1:])

    def _resolve_history(self, line: str) -> str:
        """Expand ``!!`` and ``!n`` history references.

        Raises:
            ValueError: If the history reference is invalid.
        """
        if not line.startswith("!"):
            return line
        if line == "!!":
            if not self.command_history:
                raise ValueError("No commands in history.")
            return self.command_history[-1]
        index_text = line[1:]
        if index_text.isdigit():
            index = int(index_text)
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            raise ValueError(f"History entry {index} does not exist.")
        raise ValueError(f"Invalid history reference '{line}'.")

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Validate four integer coordinates.

        Args:
            tokens: Four string tokens: restaurant x, y, customer x, y.

        Returns:
            The four coordinates as integers.

        Raises:
            ValueError: If the count, type, or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("Exactly four coordinates are required: rx ry cx cy.")
        values: List[int] = []
        names = ("restaurant x", "restaurant y", "customer x", "customer y")
        for token, name in zip(tokens, names):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{name} must be an integer, got '{token}'.") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{name} {value} is out of range 0-{MAP_SIZE}.")
            values.append(value)
        return values[0], values[1], values[2], values[3]

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order and dispatch it to the best rider."""
        tokens = args
        if not tokens:
            tokens = self.reader("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self.writer(f"Input error: {exc}")
            return

        order = self.order_manager.create_order((rx, ry), (cx, cy))
        rider, added = self.order_manager.dispatch(order)
        self.writer(f"Restaurant grid cell : {order.res_pos}")
        self.writer(f"Customer grid cell   : {order.cus_pos}")
        self.writer(f"New rider added     : {'yes' if added else 'no'}")
        if rider is None:
            self.writer("No rider available. Order remains pending (insufficient funds).")
            return

        self.writer(f"Assigned rider      : #{rider.rider_id}")
        route = self.planner.plan_route(
            [(rider.x, rider.y), order.res_pos, order.cus_pos], speed=rider.speed
        )
        self.writer(self.display.render_route_summary(route, rider.speed))
        self.writer(self.display.render_map(self.system.riders, [order], route))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self.writer(
            self.display.render_status(
                self.system.funds, self.system.simulated_time, self.system.riders
            )
        )

    def _cmd_orders(self, args: List[str]) -> None:
        """Show details of all orders."""
        self.writer(self.display.render_orders(self.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the event history for all riders."""
        self.writer(self.display.render_rider_history(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.writer(self.display.render_map(self.system.riders, self.order_manager.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.writer("Input error: tick count must be an integer.")
                return
            if not 1 <= count <= 10000:
                self.writer("Input error: tick count must be between 1 and 10000.")
                return
        for _ in range(count):
            self.system.tick()
        busy = sum(1 for r in self.system.riders if not r.is_idle())
        self.writer(
            f"Advanced {count} tick(s). Time={self.system.simulated_time}, "
            f"busy riders={busy}/{len(self.system.riders)}."
        )

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path, self.order_manager.orders)
            self.writer(f"State saved to {path}.")
        except OSError as exc:
            self.writer(f"Error: could not save state: {exc}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self.writer("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self.writer(f"{index:>4}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self.writer(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.writer("Goodbye.")
        self.system.set_running(False)
