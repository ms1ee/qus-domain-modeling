"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python main.py [config.json]

The simulation advances only when the ``step`` command is used, so that each
iteration of the main loop corresponds to one user action and each tick is
one unit of simulated time.
"""

import logging
import math
import os
import sys
from typing import Callable, Dict, List, Optional

from display_manager import DisplayManager
from input_manager import InputManager
from order import AssignmentError, OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = """
==========================================================
  Food Delivery Order Dispatch System - Simulator
  Type 'help' for a list of commands.
==========================================================
"""

HELP_TEXT = """
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Create an order; prompts for coordinates if omitted
  status               (st) Show funds, riders, and their current orders
  orders               (o) Show all orders with time, distance and rider
  riders               (r) Show every rider status change log
  map                  (m) Show the ASCII map with riders and active orders
  step [n]             (t) Advance the simulation by n ticks (default 1)
  save [file]          (w) Save the state as JSON (default: state.json)
  history              (h) Show command history
  !!                       Repeat the previous command
  help                 (?) Show this help
  quit                 (q, exit) Leave the program

Coordinates range from 0 to 800. Restaurant and customer points are
snapped to the centre of their 100x100 grid cell.
"""

MAX_STEP = 10000


def configure_logging() -> None:
    """Send detailed logs to ``dispatch.log`` in the working directory."""
    try:
        logging.basicConfig(
            filename="dispatch.log",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and all managers.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system: SystemManager = init_system(config_path)
        self.orders = OrderManager(self.system)
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inp = InputManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the user quits."""
        print(BANNER)
        while self.system.is_running:
            try:
                name, args = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            if not name:
                continue
            handler = self._handlers.get(name)
            if handler is None:
                print(f"Unknown command '{name}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except (ValueError, AssignmentError, RuntimeError) as exc:
                print(f"Error: {exc}")
            except Exception:  # Error recovery: keep the session alive.
                logger.exception("Unexpected error while running '%s'", name)
                print("An unexpected error occurred; the system state was kept. "
                      "See dispatch.log for details.")
        print("Goodbye.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create and assign an order.

        Args:
            args: Optional four coordinates; prompted for if missing.
        """
        tokens = args
        if not tokens:
            tokens = self.inp.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).replace(",", " ").split()
        coords = self.inp.validate_coordinates(tokens)
        order = self.orders.create_order(coords[0:2], coords[2:4])
        rider, recruited = self.orders.submit_order(order)

        route = self.planner.plan_route(
            (rider.x, rider.y), [order.restaurant_pos, order.customer_pos]
        )
        estimated = math.ceil(route.length / rider.speed) if route.length else 0
        recruit_text = f"yes (rider {rider.rider_id})" if recruited else "no"
        print(f"Order {order.id} accepted.")
        print(f"  Restaurant grid point: {order.restaurant_pos}")
        print(f"  Customer grid point:   {order.customer_pos}")
        print(f"  New rider added:       {recruit_text}")
        print(f"  Assigned rider:        {rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Route length:          {route.length} units, "
              f"estimated time {estimated} ticks")
        print("  Route map (current position -> restaurant -> customer):")
        print(self.display.render_map(
            self.system.riders,
            self._active_orders(),
            route.points,
        ))

    def cmd_status(self, _args: List[str]) -> None:
        """Print the system snapshot."""
        print(self.display.format_status(
            self.system.funds,
            self.system.current_tick,
            self.system.riders,
            self.system.max_riders,
        ))

    def cmd_orders(self, _args: List[str]) -> None:
        """Print the order table."""
        print(self.display.format_orders(self.orders.orders))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print the status-change history of all riders."""
        print(self.display.format_rider_history(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, self._active_orders()))

    def cmd_step(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1 to 10000).

        Raises:
            ValueError: If the count is not a valid integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.") from None
            if not 1 <= count <= MAX_STEP:
                raise ValueError(f"Step count must be between 1 and {MAX_STEP}.")
        for _ in range(count):
            completed = self.system.tick()
            for order in completed:
                print(f"Tick {self.system.current_tick}: order {order.id} delivered "
                      f"by rider {order.rider_id} (time {order.time_taken}, "
                      f"distance {order.distance}).")
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}, "
              f"funds: {self.system.funds}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file.

        Args:
            args: Optional file path (default ``state.json``).
        """
        path = args[0] if args else "state.json"
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        print(self.inp.show_history())

    def cmd_help(self, _args: List[str]) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    def _active_orders(self) -> list:
        """Return orders that are not yet completed."""
        return [o for o in self.orders.orders if o.status != "completed"]


def main(argv: Optional[List[str]] = None) -> None:
    """Program entry point.

    Args:
        argv: Command-line arguments; the first optional item is a config path.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else ("config.json" if os.path.exists("config.json") else None)
    configure_logging()
    app = DispatchApp(config_path)
    app.run()


if __name__ == "__main__":
    main()
