"""Command parsing, input validation and the interactive command loop."""

from __future__ import annotations

import logging
import re

from config import MAP_SIZE
from display import DisplayManager
from globalvar import get_value
from order import OrderManager, find_best_rider_for_order
from path_planner import PathPlanner
from system import SystemManager

try:  # Enables arrow-key navigation through history where readline exists.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Use 'tick [n]' to advance the simulation clock."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800 each)
  status  (st)         Show funds, tick, riders and their orders
  orders  (o)          Show all orders with time, distance and rider
  riders  (r)          Show every rider status-change log entry
  map     (m)          Show the ASCII map with riders and active orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [path] (sv)     Save the system state as JSON
  history (hist)       Show command history
  !!  /  !N            Re-run the last command / command number N
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program
Map legend: R rider, S restaurant, C customer, # street, . cell interior, * route"""

ALIASES = {
    "s": "start", "st": "status", "o": "orders", "r": "riders", "m": "map",
    "t": "tick", "sv": "save", "hist": "history", "h": "help", "?": "help",
    "q": "quit", "x": "exit",
}

COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")


def parse_coordinates(text: str) -> list:
    """Parse and validate four integer coordinates.

    Args:
        text: Text containing four integers separated by spaces or commas.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the count, type or range of any value is invalid.
    """
    tokens = [t for t in re.split(r"[\s,]+", text.strip()) if t]
    if len(tokens) != 4:
        raise ValueError(f"expected 4 integer coordinates, got {len(tokens)}")
    values = []
    for name, token in zip(COORD_NAMES, tokens):
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{token}'") from None
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{name} must be within 0-{MAP_SIZE}, got {value}")
        values.append(value)
    return values


def parse_tick_count(args) -> int:
    """Parse the optional argument of the 'tick' command.

    Args:
        args: Argument tokens following the command name.

    Returns:
        Number of ticks to advance (1-1000).

    Raises:
        ValueError: If the argument is not a valid positive integer.
    """
    if not args:
        return 1
    try:
        count = int(args[0])
    except ValueError:
        raise ValueError(f"tick count must be an integer, got '{args[0]}'") from None
    if not 1 <= count <= 1000:
        raise ValueError("tick count must be between 1 and 1000")
    return count


class InputManager:
    """Reads commands, validates them, executes them and keeps history.

    Attributes:
        system: SystemManager controlling funds, riders and the clock.
        order_manager: OrderManager holding orders.
        display: DisplayManager used for all output text.
        command_history: List of executed command lines.
    """

    def __init__(self, system: SystemManager, order_manager: OrderManager,
                 display: DisplayManager = None, input_func=None, output_func=None) -> None:
        """Create the command interface.

        Args:
            system: System manager instance.
            order_manager: Order manager instance.
            display: Optional DisplayManager (created when omitted).
            input_func: Optional replacement for ``input``.
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history: list = []
        self._input = input_func or input
        self._print = output_func or print
        self._completed_ids: set = set()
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

    def run(self) -> None:
        """Run the main interactive loop until the system is stopped."""
        self._print(BANNER)
        while self.system.is_running:
            try:
                raw = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self.system.stop()
                break
            line = raw.strip()
            if not line:
                continue
            line = self._expand_history(line)
            if line is None:
                continue
            self.command_history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # Graceful recovery: keep the loop alive.
                logger.exception("Command failed: %s", line)
                self._print(f"Error: {exc}. The system state has been preserved.")
            self.check_consistency()
        self._print("Goodbye.")

    def _expand_history(self, line: str):
        """Resolve '!!' and '!N' shortcuts to earlier commands."""
        if line == "!!":
            if not self.command_history:
                self._print("No commands in history.")
                return None
            return self.command_history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._print(f"No history entry {index}.")
            return None
        return line

    def execute(self, line: str) -> None:
        """Parse and dispatch one command line.

        Args:
            line: Raw command text.
        """
        parts = line.split(maxsplit=1)
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        args = parts[1].split() if len(parts) > 1 else []
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        handler(args)

    def check_consistency(self) -> None:
        """Verify and repair rider/order state after each command."""
        riders = get_value("riders") or []
        for rider in riders:
            try:
                rider.recover()
            except Exception:  # pragma: no cover - defensive
                logger.exception("Recovery failed for rider #%d", rider.rider_id)
        assigned_ids = {o.id for r in riders for o in r.orders}
        before = len(self.order_manager.pending)
        self.order_manager.pending = [
            o for o in self.order_manager.pending if o.id not in assigned_ids
        ]
        if len(self.order_manager.pending) != before:
            logger.warning("Removed %d orders already assigned from pending queue",
                           before - len(self.order_manager.pending))
        if not isinstance(get_value("funds"), int):
            logger.warning("Funds value corrupted; resetting to 0")
            self.system.funds = 0

    def cmd_start(self, args) -> None:
        """Create an order from four coordinates and assign it to a rider."""
        if args:
            text = " ".join(args)
        else:
            text = self._input("Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
        try:
            rx, ry, cx, cy = parse_coordinates(text)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}")
            return

        new_riders = self.system.recruit_riders()
        order = self.order_manager.create_order(rx, ry, cx, cy)
        rider = find_best_rider_for_order(order)
        if rider is None:
            self._print(f"No rider available. Order #{order.id} is queued "
                        f"(funds: {self.system.funds}).")
            return

        self.order_manager.assign(order, rider)
        route = self.planner.plan_multi(
            (rider.x, rider.y),
            [order.restaurant_access, order.customer_access],
            rider.speed,
        )
        self._print(self.display.render_intake(order, new_riders, rider, route))

    def cmd_status(self, args) -> None:
        """Print the system status snapshot."""
        riders = self.system.riders
        self._print(self.display.render_status(
            self.system.funds, self.system.current_tick, riders,
            self.order_manager.active_orders()))

    def cmd_orders(self, args) -> None:
        """Print the table of all orders."""
        self._print(self.display.render_orders(self.order_manager.orders))

    def cmd_riders(self, args) -> None:
        """Print the status-change log for all riders."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        self._print(self.display.render_map(
            riders=self.system.riders, orders=self.order_manager.active_orders()))
        self._print(self.display.render_map.__self__ and
                    "Legend: R rider | S restaurant | C customer | # street | . cell interior")

    def cmd_tick(self, args) -> None:
        """Advance the simulation clock by one or more ticks."""
        try:
            count = parse_tick_count(args)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}")
            return
        for _ in range(count):
            self.system.advance_tick()
            tick = self.system.current_tick
            for order in self.order_manager.assign_pending():
                self._print(f"[tick {tick}] Order #{order.id} assigned to rider #{order.rider_id}")
            completed_now = {o.id for o in self.order_manager.completed_orders()}
            for order_id in sorted(completed_now - self._completed_ids):
                self._print(f"[tick {tick}] Order #{order_id} delivered")
            self._completed_ids = completed_now
            for rider in self.system.recruit_riders():
                self._print(f"[tick {tick}] New rider #{rider.rider_id} recruited")
        self._print(f"Now at tick {self.system.current_tick}. Funds: {self.system.funds}. "
                    f"Riders: {len(self.system.riders)}.")

    def cmd_save(self, args) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path, self.order_manager)
            self._print(f"State saved to {path}.")
        except OSError as exc:
            self._print(f"Could not save state: {exc}")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.command_history:
            self._print("No commands in history.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {command}")

    def cmd_help(self, args) -> None:
        """Print the command help text."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()
