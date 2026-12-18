"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import sys
from typing import Callable, Dict, List, Optional

import system
from display import DisplayManager
from input_manager import InputError, InputManager, parse_coordinates
from order import dispatch_order
from order_model import Order
from path_planner import PathPlanner
from persistence import load_config, save_snapshot

CONFIG_PATH = "config.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order; prompts for coordinates if omitted
  status               (st) Show funds, riders and their orders
  orders               (o)  Show all orders
  riders               (r)  Show every rider's status-change history
  map                  (m)  Show the ASCII map with riders and active orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [path]          (w)  Save a JSON snapshot (default snapshot.json)
  history                   Show command history
  !! / !n                   Re-run the last command / command number n
  help                 (h)  Show this help
  quit / exit          (q)  Leave the program
"""


class DispatchApp:
    """Interactive application that routes user commands to handlers."""

    def __init__(self) -> None:
        """Create the input and display helpers and register command handlers."""
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.do_start,
            "status": self.do_status,
            "orders": self.do_orders,
            "riders": self.do_riders,
            "map": self.do_map,
            "tick": self.do_tick,
            "save": self.do_save,
            "history": self.do_history,
            "help": self.do_help,
            "quit": self.do_quit,
            "exit": self.do_quit,
        }

    def do_start(self, args: List[str]) -> None:
        """Create and dispatch an order, then show the route and assignment result."""
        if args:
            tokens = args
        else:
            tokens = None
        try:
            if tokens is None:
                values = InputManager.read_coordinates(input)
            else:
                values = parse_coordinates(tokens)
        except InputError as exc:
            print(f"Input error: {exc}")
            return

        riders_before = len(system.get_riders())
        order = Order(values[:2], values[2:])
        rider = dispatch_order(order)
        if rider is None:
            print("Order could not be assigned: no rider is available.")
            return

        new_rider = len(system.get_riders()) > riders_before
        route = PathPlanner().trace_route(rider.x, rider.y,
                                          [order.restaurant, order.customer], rider.speed)
        ticks = len(route) - 1
        print(f"Order #{order.id} created.")
        print(f"  Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        print(f"  Customer grid point:   ({order.customer_x}, {order.customer_y})")
        print(f"  New rider added: {'yes' if new_rider else 'no'}")
        print(f"  Assigned to rider {rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Estimated route time: {ticks} tick(s) from current position")
        print(self.display.render_map(riders=[rider], orders=[order], route=route))

    def do_status(self, args: List[str]) -> None:
        """Print a snapshot of system state and any consistency issues."""
        print(self.display.render_status(system.get_funds(), system.get_riders(),
                                         system.get_current_time()))
        for rider in system.get_riders():
            for order in rider.orders:
                if order.status != "completed":
                    print(f"    Rider {rider.rider_id} -> order #{order.id}: {order.status}")
        issues = system.check_consistency()
        if issues:
            print("Consistency issues:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("Consistency check: OK")

    def do_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.render_orders(system.get_orders()))

    def do_riders(self, args: List[str]) -> None:
        """Print every rider's recorded status changes."""
        print(self.display.render_rider_log(system.get_riders()))

    def do_map(self, args: List[str]) -> None:
        """Print the map with current rider positions and active orders."""
        active = [o for o in system.get_orders() if o.status != "completed"]
        print(self.display.render_map(riders=system.get_riders(), orders=active))

    def do_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Input error: tick count must be an integer")
                return
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            print(f"Input error: tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
            return
        for _ in range(count):
            system.tick()
        print(f"Advanced {count} tick(s). Current time: {system.get_current_time()}")

    def do_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the current state."""
        path = args[0] if args else "snapshot.json"
        try:
            save_snapshot(path)
            print(f"Snapshot saved to {path}")
        except OSError as exc:
            print(f"Could not save snapshot: {exc}")

    def do_history(self, args: List[str]) -> None:
        """Print the command history with numbers usable by !n."""
        if not self.inputs.command_history:
            print("History is empty.")
            return
        for index, command in enumerate(self.inputs.command_history, start=1):
            print(f"  {index:>3}  {command}")

    def do_help(self, args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def do_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        system.stop()
        print("Goodbye.")

    def execute(self, raw_line: str) -> None:
        """Expand, record, parse and dispatch one command line.

        Args:
            raw_line: Line typed by the user.
        """
        line = self.inputs.expand(raw_line)
        if not line.strip():
            return
        self.inputs.record(line)
        command, args = self.inputs.parse(line)
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for a list of commands.")
            return
        handler(args)

    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while system.is_running():
            try:
                raw = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.execute(raw)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:  # keep the simulator alive after unexpected failures
                logging.getLogger(__name__).exception("Command failed")
                print("An unexpected error occurred; the system state was preserved.")


def main(argv: Optional[List[str]] = None) -> int:
    """Initialise the system and start the interactive application.

    Args:
        argv: Optional argument list (unused, reserved for future options).

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    system.configure(load_config(CONFIG_PATH))
    system.init_system()
    DispatchApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
