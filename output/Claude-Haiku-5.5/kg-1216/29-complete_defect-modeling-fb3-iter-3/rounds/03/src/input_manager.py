"""Command parsing, input validation and the interactive command loop."""

import logging
import math
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner, validate_coordinate
from rider import STATE_NAMES, Rider
from system import SystemManager

logger = logging.getLogger(__name__)

DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "quit",
    "exit": "quit",
}

COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (coordinates 0-800) and assign a rider (alias: s)
  status               Show funds, riders and active orders (alias: st)
  orders               List all orders with time, distance and rider (alias: o)
  riders               Show status-change logs of all riders (alias: r)
  map                  Show the ASCII map (alias: m)
  tick [n]             Advance the simulation by n ticks, default 1 (alias: t)
  save [file]          Save state to a JSON file (alias: w)
  history              Show command history
  !!                   Repeat the previous command
  help                 Show this help (alias: h, ?)
  quit / exit          Leave the program (alias: q, x)
Shortcut: start may also be given inline, e.g. "start 100 200 700 600"."""


class InputError(ValueError):
    """Raised for invalid user input or commands that cannot be executed."""


class InputManager:
    """Parses user commands, validates arguments and dispatches handlers."""

    def __init__(
        self,
        system: SystemManager,
        order_manager: Optional[OrderManager] = None,
        display: Optional[DisplayManager] = None,
        planner: Optional[PathPlanner] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: The system manager holding funds, riders and time.
            order_manager: Order manager; a new one is created if omitted.
            display: Display manager; a new one is created if omitted.
            planner: Path planner used for route previews.
        """
        self.system = system
        self.order_manager = order_manager or OrderManager()
        self.display = display or DisplayManager()
        self.planner = planner or PathPlanner()
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], Optional[bool]]] = {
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
        }

    # ------------------------------------------------------------ parsing
    @staticmethod
    def split_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw input line into a canonical command name and arguments."""
        parts = line.strip().split()
        if not parts:
            return "", []
        name = parts[0].lower()
        return COMMAND_ALIASES.get(name, name), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
        """Parse and validate the four order coordinates.

        Accepts whitespace- or comma-separated integers.

        Raises:
            InputError: If the count is wrong, a value is not an integer, or a
                value lies outside 0-800.
        """
        cleaned = [t for t in re.split(r"[\s,]+", " ".join(tokens)) if t]
        if len(cleaned) != 4:
            raise InputError(
                "expected 4 integers (restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(cleaned)}"
            )
        values: List[int] = []
        for name, token in zip(COORDINATE_NAMES, cleaned):
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"{name} must be an integer, got '{token}'") from None
            try:
                validate_coordinate(value, name)
            except ValueError as exc:
                raise InputError(str(exc)) from None
            values.append(value)
        return values[0], values[1], values[2], values[3]

    # ------------------------------------------------------------ dispatch
    def execute(self, line: str) -> bool:
        """Execute one command line.

        Returns:
            False when the program should exit, True otherwise.
        """
        stripped = line.strip()
        if not stripped:
            return True
        if stripped == "!!":
            if not self.command_history:
                print("No previous command.")
                return True
            stripped = self.command_history[-1]
            print(f"Repeating: {stripped}")
        self.command_history.append(stripped)

        name, args = self.split_command(stripped)
        handler = self._handlers.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the list of commands.")
            return True
        try:
            result = handler(args)
        except InputError as exc:
            print(f"Error: {exc}")
            return True
        except EOFError:
            raise
        except Exception:
            logger.exception("Command failed: %s", stripped)
            print("Unexpected internal error; the system state has been preserved.")
            return True
        return result is not False

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self._enable_line_editing()
        print("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = input("dispatch> ")
                keep_going = self.execute(line)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Type 'quit' to exit.")
                continue
            if not keep_going:
                break
        self.system.running = False

    @staticmethod
    def _enable_line_editing() -> None:
        """Enable arrow-key history editing when ``readline`` is available."""
        try:
            import readline  # noqa: F401
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    # ------------------------------------------------------------ helpers
    def _active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.order_manager.orders if order.status != "completed"]

    def _print_order_summary(self, order: Order, rider: Rider, new_riders: List[Rider]) -> None:
        """Print the result of a successful ``start`` command."""
        cell_r = (order.restaurant_x // 100, order.restaurant_y // 100)
        cell_c = (order.customer_x // 100, order.customer_y // 100)
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(
            f"  Restaurant: grid cell {cell_r} center ({order.restaurant_x},{order.restaurant_y})"
        )
        print(
            f"  Customer:   grid cell {cell_c} center ({order.customer_x},{order.customer_y})"
        )
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"  New rider recruited: {ids} (funds now {self.system.funds})")
        else:
            print("  No new rider recruited.")

        queued = len(rider.orders)
        prior = rider.orders[-2] if queued > 1 else None
        base = (prior.customer_x, prior.customer_y) if prior is not None else (rider.x, rider.y)
        route = self.planner.plan_sequence(base, [order.restaurant, order.customer], rider.speed)
        print(
            f"  Assigned rider: #{rider.rider_id} at ({rider.x},{rider.y}) "
            f"state={STATE_NAMES.get(rider.state, rider.state)} queued orders={queued}"
        )
        print("Route map (rider -> restaurant -> customer):")
        print(self.display.render_map(self.system.riders, self._active_orders(), route.points()))
        eta = math.ceil(route.total_distance / rider.speed) if route.total_distance else 0
        print(
            f"  Route distance: {route.total_distance} units | speed: {rider.speed} units/tick | "
            f"estimated time: {eta} ticks"
        )

    # ------------------------------------------------------------ handlers
    def cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and assign a rider."""
        tokens = list(args)
        if not tokens:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = [t for t in re.split(r"[\s,]+", input(prompt).strip()) if t]
        rx, ry, cx, cy = self.parse_coordinates(tokens)

        new_riders = self.system.recruit_riders()
        order = self.order_manager.create_order((rx, ry), (cx, cy))
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.order_manager.cancel_order(order)
            cost = int(self.system.config.get("rider_cost", 300))
            raise InputError(
                f"no rider available and funds ({self.system.funds}) are below "
                f"the recruitment cost ({cost})"
            )
        self._print_order_summary(order, rider, new_riders)
        return None

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        print(
            self.display.format_status(
                self.system.funds,
                self.system.current_tick,
                self.system.riders,
                self.order_manager.orders,
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.format_orders(self.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change records of all riders."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self._active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock by one or more ticks."""
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError("tick count must be an integer") from None
        else:
            count = 1
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")

        already_done = {o.id for o in self.order_manager.orders if o.status == "completed"}
        recruited: List[Rider] = []
        for _ in range(count):
            recruited.extend(self.system.advance_tick())

        print(f"Advanced {count} tick(s); current tick = {self.system.current_tick}.")
        for order in self.order_manager.orders:
            if order.status == "completed" and order.id not in already_done:
                print(
                    f"  Order #{order.id} delivered by rider #{order.rider_id} at tick "
                    f"{order.completion_time} (time taken {order.time_taken})"
                )
        for rider in recruited:
            print(f"  New rider recruited: #{rider.rider_id} (funds now {self.system.funds})")
        return None

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not save state to {path}: {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            print("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> bool:
        """Stop the main loop."""
        self.system.running = False
        print("Shutting down dispatch simulator.")
        return False
