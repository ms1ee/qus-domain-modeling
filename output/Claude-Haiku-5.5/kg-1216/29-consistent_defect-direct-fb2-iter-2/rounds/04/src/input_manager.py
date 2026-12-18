"""Command-line interaction: parsing, validation, shortcuts and history."""

import logging
import math
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import globalvar
from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

try:  # Enables arrow-key editing and history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS_PER_CALL = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"

ALIASES: Dict[str, str] = {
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
    "e": "exit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [n]  Create an order: restaurant then customer coordinates (0-1000)
  status               [s]  Funds, tick and every rider's status
  orders               [o]  All orders with time, distance and rider
  riders               [r]  Full status-change log for every rider
  map                  [m]  ASCII map of riders and active orders
  tick [n]             [t]  Advance the simulation by n ticks (default 1)
  save [path]          [w]  Save state to JSON (default dispatch_state.json)
  history                   Show command history
  !!                        Repeat the last command; !N repeats history entry N
  help                 [h]  Show this help
  quit / exit          [q]  Leave the program
"""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers."""

    def __init__(
        self,
        system_manager: SystemManager,
        order_manager: Optional[OrderManager] = None,
        display: Optional[DisplayManager] = None,
        input_func: Callable[[str], str] = input,
        output: Callable[..., None] = print,
    ) -> None:
        """Wire the interface to the system components.

        Args:
            system_manager: Core system state holder.
            order_manager: Order creation and dispatch (created if None).
            display: Renderer (created if None).
            input_func: Function used to read a line (injectable for tests).
            output: Function used to print text.
        """
        self.system = system_manager
        self.order_manager = order_manager or OrderManager(system_manager)
        self.display = display or DisplayManager()
        self._input = input_func
        self._output = output
        self.history: List[str] = []
        self._handlers: Dict[str, Callable[[Sequence[str]], None]] = {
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

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _print(self, text: str = "") -> None:
        self._output(text)

    @staticmethod
    def parse_coordinates(text: str) -> Tuple[int, int, int, int]:
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Raw user text, e.g. ``"100 200 300 400"``.

        Returns:
            ``(restaurant_x, restaurant_y, customer_x, customer_y)``.

        Raises:
            ValueError: If the count, type or range of values is invalid.
        """
        tokens = [tok for tok in re.split(r"[\s,]+", text.strip()) if tok]
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values[0], values[1], values[2], values[3]

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until quit/exit or end of input."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                break
            try:
                self.handle(line)
            except Exception as exc:  # Error recovery: keep the session alive.
                logger.exception("Unexpected error while handling command")
                self._print(f"Error: {exc}. System state preserved; please try again.")
        self.system.stop()

    def handle(self, line: str) -> None:
        """Process one command line.

        Supports ``!!`` (repeat last), ``!N`` (repeat history entry N),
        command aliases and case-insensitive command names.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.history:
                self._print("No previous command.")
                return
            text = self.history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                self._print(f"No history entry {index}.")
                return
            text = self.history[index - 1]

        self.history.append(text)
        parts = text.split()
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        handler(parts[1:])

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, assign it and show the rider's route map."""
        if args:
            text = " ".join(args)
        else:
            text = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y (blank to cancel): "
            )
            if not text.strip():
                self._print("Order cancelled.")
                return
        try:
            rx, ry, cx, cy = self.parse_coordinates(text)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}. Expected four integers in range 0-1000.")
            return

        order, rider, new_rider = self.order_manager.submit((rx, ry), (cx, cy))
        self._print(f"Order #{order.id} created at tick {order.start_tick}.")
        self._print(f"  Restaurant (grid): ({order.res_pos[0]}, {order.res_pos[1]})")
        self._print(f"  Customer (grid):   ({order.cus_pos[0]}, {order.cus_pos[1]})")
        if rider is None:
            self._print("  No rider available and none could be recruited; order is pending.")
            return
        self._print(f"  New rider recruited: {'yes' if new_rider else 'no'}")
        self._print(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")

        stops = [(o.res_pos, o.cus_pos) for o in rider.active_orders()]
        route = PathPlanner.plan_route((rider.x, rider.y), stops)
        length = PathPlanner.route_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        self._print(f"  Route length: {length} units, estimated time: {eta} ticks")
        self._print(self.display.render_map([rider], rider.active_orders(), route))

    def cmd_status(self, args: Sequence[str]) -> None:
        """Print funds, tick and every rider's status and order list."""
        self._print(
            self.display.render_status(self.system.funds, self.system.riders, self.system.tick_count)
        )

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Print details for all orders."""
        orders = globalvar.get_value("orders", []) or []
        self._print(self.display.render_orders(orders))

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Print the status-change log of every rider."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: Sequence[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        orders = globalvar.get_value("orders", []) or []
        self._print(self.display.render_map(self.system.riders, orders))

    def cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation clock by N ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"'{args[0]}' is not an integer.")
                return
        if not 1 <= count <= MAX_TICKS_PER_CALL:
            self._print(f"Tick count must be between 1 and {MAX_TICKS_PER_CALL}.")
            return

        orders = globalvar.get_value("orders", []) or []
        completed_before = sum(1 for o in orders if o.status == "completed")
        for _ in range(count):
            self.system.tick()
        completed_after = sum(1 for o in orders if o.status == "completed")

        self._print(f"Advanced {count} tick(s); now at tick {self.system.tick_count}.")
        self._print(f"Orders delivered during this run: {completed_after - completed_before}")
        issues = self.system.check_consistency()
        for issue in issues:
            self._print(f"Consistency warning: {issue}")

    def cmd_save(self, args: Sequence[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save to '{path}': {exc}")
            return
        self._print(f"State saved to {path}.")

    def cmd_history(self, args: Sequence[str]) -> None:
        """List previously entered commands."""
        if not self.history:
            self._print("History is empty.")
            return
        for index, entry in enumerate(self.history, start=1):
            self._print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Show the command reference."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> None:
        """Stop the main loop."""
        self._print("Goodbye.")
        self.system.stop()
