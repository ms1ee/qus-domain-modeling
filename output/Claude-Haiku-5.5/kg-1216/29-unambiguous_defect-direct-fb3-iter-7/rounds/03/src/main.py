"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``.  Only the Python standard library is used.
"""

import logging
import os
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "simulation_state.json"
MAX_TICKS_PER_COMMAND = 10000


def _setup_logging() -> None:
    """Configure logging from the ``DISPATCH_LOG_LEVEL`` environment variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class Application:
    """Holds the managers and dispatches user commands."""

    def __init__(self) -> None:
        """Initialise the system state and all managers."""
        self.system = init_system()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system is shut down."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running():
            line = self.inputs.read_line("> ")
            if not line.strip():
                continue
            try:
                command, args = self.inputs.resolve_command(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self._handlers[command](args)
                self.inputs.add_history(line.strip())
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # Error recovery: keep the simulation alive.
                logger.exception("Unexpected error while running '%s'", command)
                print("An unexpected error occurred; system state was preserved.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and assign a rider."""
        if args:
            tokens = args
        else:
            print("Enter: restaurant_x restaurant_y customer_x customer_y (0-800)")
            tokens = self.inputs.read_line("coords> ").split()
        values = self.inputs.parse_coordinates(tokens)
        order = self.orders.create_order((values[0], values[1]),
                                         (values[2], values[3]))
        rider, new_rider = self.orders.assign_order(order)
        if rider is None:
            print(f"Order #{order.id} created but no rider is available "
                  f"(funds: {self.system.get_funds()}). It remains pending.")
            return
        route, ticks = self.orders.plan_route(rider)
        route_length = (len(route) - 1) * 50
        print(self.display.render_route_summary(
            order, rider, route_length, ticks, new_rider,
            self.system.get_funds()))
        print(self.display.render_map(self.system.get_riders(),
                                      self.orders.list_orders(), route))

    def _cmd_status(self, args: List[str]) -> None:
        """Show funds, riders and a consistency check."""
        issues = self.system.check_consistency()
        print(self.display.render_status(self.system.get_funds(),
                                         self.system.get_time(),
                                         self.system.get_riders(), issues))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        print(self.display.render_orders(self.orders.list_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the event history of every rider."""
        print(self.display.render_rider_logs(self.system.get_riders()))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.get_riders(),
                                      self.orders.list_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_positive_int(args, 1, MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            self.system.tick()
        print(f"Simulated time is now {self.system.get_time()} tick(s).")

    def _cmd_save(self, args: List[str]) -> None:
        """Export the system state to a JSON file."""
        path = self.inputs.parse_optional_path(args, DEFAULT_SAVE_PATH)
        try:
            self.system.export_state(path)
        except OSError as exc:
            raise ValueError(f"Could not write '{path}': {exc}") from exc
        print(f"State saved to {path}.")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()
        print("Goodbye.")


def main() -> Optional[int]:
    """Program entry point.

    Returns:
        Process exit code.
    """
    _setup_logging()
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
