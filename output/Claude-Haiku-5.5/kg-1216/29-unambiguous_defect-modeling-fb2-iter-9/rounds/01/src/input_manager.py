"""Command-line parsing, input validation, history and command dispatch."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from order import OrderManager, find_best_rider_for_order, parse_order_coordinates
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

try:  # Enables arrow-key command history where the platform supports it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "d": "dismiss",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Create an order: restaurant then customer coordinates (0-800)
  status               (st)  Funds, riders, state and order list for each rider
  orders               (o)   Details of all orders
  riders               (r)   Status-change log of all riders
  map                  (m)   Show the ASCII street map
  tick [n]             (t)   Advance the simulation by n ticks (default 1)
  dismiss <rider_id>   (d)   Remove an idle rider
  save [path]          (sv)  Save system state as JSON
  history              (hist)Show command history
  help                 (h)   Show this help
  quit | exit          (q/x) Exit the program"""


class InputManager:
    """Reads user commands, validates them and dispatches to handlers."""

    PROMPT = "dispatch> "
    MAX_TICKS_PER_COMMAND = 1000

    def __init__(self, system: SystemManager, input_func: Optional[Callable[[str], str]] = None) -> None:
        """Create the input manager.

        Args:
            system: The system manager that owns funds and riders.
            input_func: Optional replacement for ``input`` (useful for tests).
        """
        self.system = system
        self.command_history: List[str] = []
        self.display = DisplayManager()
        self.order_manager = OrderManager()
        self.planner = PathPlanner()
        self._input = input_func or input
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "dismiss": self.cmd_dismiss,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive main loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input(self.PROMPT)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nUse 'quit' to exit.")
                continue
            self.process_line(line)
        print("Goodbye.")

    def process_line(self, line: str) -> None:
        """Parse and execute a single command line.

        Args:
            line: Raw user input.
        """
        line = line.strip()
        if not line:
            return
        self.command_history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        args = tokens[1:]
        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception:  # Error recovery: keep the simulation alive.
            logger.exception("Unexpected error while running '%s'", name)
            print("An unexpected error occurred; the system state has been preserved.")

    def _map_orders(self) -> list:
        """Return active orders for map rendering."""
        return self.order_manager.active_orders()

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the route map.

        Args:
            args: Four coordinates, or empty to be prompted for them.
        """
        if not args:
            args = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = parse_order_coordinates(args)
        order = self.order_manager.create_order(values)

        new_rider = None
        if not self.system.has_idle_rider():
            new_rider = self.system.recruit_rider()

        rider = find_best_rider_for_order(order)
        if rider is None:
            self.order_manager.cancel(order)
            print("No rider is available and funds are insufficient to recruit one. Order cancelled.")
            return

        self.order_manager.assign(order, rider)
        route = self.planner.plan_multi(
            [rider.position, order.restaurant_pos, order.customer_pos]
        )
        eta = math.ceil(route.total_length / rider.speed) if route.total_length else 0

        print(f"Order #{order.id} accepted.")
        print(
            f"  Input:  restaurant=({values[0]}, {values[1]}) "
            f"customer=({values[2]}, {values[3]})"
        )
        print(
            f"  Grid:   restaurant={order.restaurant_pos} customer={order.customer_pos} "
            f"distance={order.distance}"
        )
        print(
            f"  Rider:  #{rider.rider_id} assigned; "
            f"new rider added: {'yes' if new_rider is not None else 'no'}"
        )
        print(
            f"  Speed:  {rider.speed} units/tick; route length {route.total_length} units; "
            f"estimated {eta} tick(s)"
        )
        if len(rider.orders) > 1:
            print(f"  Note:   rider has {len(rider.orders) - 1} earlier order(s) queued first.")
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self._map_orders(),
                routes=[route.waypoints],
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        self._no_args(args, "status")
        print(
            self.display.format_status(
                self.system.funds, self.system.current_tick, self.system.riders
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        self._no_args(args, "orders")
        print(self.display.format_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status-change log."""
        self._no_args(args, "riders")
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map of riders and active orders."""
        self._no_args(args, "map")
        print(self.display.render_map(riders=self.system.riders, orders=self._map_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks to advance (1-1000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
        if not 1 <= count <= self.MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {self.MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}, funds: {self.system.funds}")

    def cmd_dismiss(self, args: List[str]) -> None:
        """Remove an idle rider from the roster.

        Args:
            args: The rider identifier.
        """
        if len(args) != 1:
            raise ValueError("usage: dismiss <rider_id>")
        try:
            rider_id = int(args[0])
        except ValueError:
            raise ValueError(f"'{args[0]}' is not an integer rider id") from None
        if self.system.get_rider(rider_id) is None:
            print(f"Rider #{rider_id} does not exist.")
        elif self.system.remove_rider(rider_id):
            print(f"Rider #{rider_id} dismissed.")
        else:
            print(f"Rider #{rider_id} is busy and cannot be dismissed.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to JSON.

        Args:
            args: Optional destination path.
        """
        try:
            path = self.system.save_state(args[0] if args else None)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        self._no_args(args, "history")
        if not self.command_history:
            print("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    @staticmethod
    def _no_args(args: Sequence[str], name: str) -> None:
        """Reject unexpected arguments for commands that take none."""
        if args:
            raise ValueError(f"'{name}' does not take arguments")
