"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run from the project root with::

    python src/main.py
"""

from __future__ import annotations

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import globalvar  # noqa: E402
import persistence  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputCommandError, InputManager  # noqa: E402
from order import OrderManager, estimate_ticks  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch.main")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-1000)
  status               (st) Show system funds, riders and their orders
  orders               (o)  Show all orders with timing and assignment
  riders               (r)  Show every rider status change event
  map                  (m)  Show the ASCII map with riders and active orders
  tick [n]             (t)  Advance simulated time by n ticks (default 1)
  save [file]               Save the simulation state as JSON
  history                   Show commands entered this session
  help                 (h)  Show this help
  quit                 (q)  Exit the program (also: exit)
  !!                        Repeat the previous command
"""


class DispatchApp:
    """Interactive application wiring the managers together.

    Attributes:
        system: The ``SystemManager``.
        orders: The ``OrderManager``.
        display: The ``DisplayManager``.
        input: The ``InputManager``.
    """

    def __init__(self) -> None:
        """Initialise global state and build the command table."""
        self.system: SystemManager = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.input = InputManager()
        self.handlers = {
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

    # ------------------------------------------------------------- commands
    def cmd_start(self, args: list[str]) -> None:
        """Create an order, recruit if needed, assign and show the route map.

        Args:
            args: Optional four coordinates; prompts if omitted.
        """
        coords = InputManager.parse_coordinates(args) if args else self.input.prompt_coordinates()
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        order, rider, new_rider = self.orders.create_order(restaurant, customer)
        eta = estimate_ticks(rider, order)
        route = PathPlanner.full_route((rider.x, rider.y), [order.res_pos, order.cus_pos])
        print(self.display.format_order_summary(order, rider, new_rider, eta))
        print(self.display.render_map(riders=[rider], orders=[order], route=[(rider.x, rider.y)] + route))

    def cmd_status(self, args: list[str]) -> None:
        """Print the system snapshot."""
        print(
            self.display.format_status(
                self.system.funds, self.system.riders, self.system.current_tick
            )
        )

    def cmd_orders(self, args: list[str]) -> None:
        """Print the order table."""
        print(self.display.format_orders(self.orders.all_orders))

    def cmd_riders(self, args: list[str]) -> None:
        """Print every rider's event log."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: list[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.active_orders(),
            )
        )

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks.
        """
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        print(
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
            f"Active orders: {len(self.orders.active_orders())}."
        )

    def cmd_save(self, args: list[str]) -> None:
        """Save the simulation state to JSON.

        Args:
            args: Optional destination file path.
        """
        path = args[0] if args else os.path.join(os.getcwd(), "simulation_state.json")
        persistence.save_state(path)
        print(f"State saved to {path}")

    def cmd_history(self, args: list[str]) -> None:
        """Print the session command history."""
        history = self.input.get_history()
        if not history:
            print("(no commands yet)")
        for index, line in enumerate(history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args: list[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    # ------------------------------------------------------------------ loop
    def run(self) -> int:
        """Run the interactive command loop until quit or end of input.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Order Dispatch System")
        print("Type 'help' for commands. Type 'quit' to exit.")
        while self.system.is_running:
            try:
                command, args = self.input.next_command()
            except EOFError:
                print()
                break
            except InputCommandError as exc:
                print(f"Error: {exc}")
                continue
            if not command:
                continue
            handler = self.handlers[command]
            try:
                handler(args)
            except InputCommandError as exc:
                print(f"Input error: {exc}")
            except (ValueError, RuntimeError, LookupError) as exc:
                print(f"Error: {exc}")
            except EOFError:
                print()
                break
            except Exception:  # Recovery path: log, verify state, continue.
                logger.exception("Unexpected error while running '%s'", command)
                print("An internal error occurred; system state has been checked.")
                for issue in self.system.check_consistency():
                    print(f"  Repaired: {issue}")
        print("Goodbye.")
        return 0


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    try:
        app = DispatchApp()
        return app.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
