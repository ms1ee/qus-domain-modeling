"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [--config FILE] [--state FILE] [--debug]``
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order_model import MAP_MAX, snap_point
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = """
==========================================
  Food Delivery Order Dispatch Simulator
  Type 'help' for commands.
==========================================
"""

HELP_TEXT = """
Commands (shortcut in brackets):
  start   [n]  Enter restaurant_x restaurant_y customer_x customer_y
               (or pass them inline: start 100 200 500 600)
  status  [s]  Show system funds and every rider's state
  orders  [o]  List all orders with details
  riders  [r]  Show the full rider event log
  map     [m]  Show the ASCII map with riders and active orders
  tick    [t]  Advance simulated time: tick [n]  (default 1)
  save         Save the system state as JSON: save [file]
  history      Show recent commands
  help    [h]  Show this help
  quit    [q]  Exit (also: exit)
  !!           Repeat the last command
Coordinates must be integers between 0 and 1000 (map uses 0-800).
"""


class Application:
    """Interactive command loop wiring together all managers."""

    def __init__(self, manager: SystemManager) -> None:
        """Create the application.

        Args:
            manager: Initialised system manager.
        """
        self.manager = manager
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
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
        """Run the main interactive loop until the user quits."""
        print(BANNER)
        while self.manager.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                command, args = self.inputs.parse_command(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # Error recovery: keep the simulator alive.
                logger.exception("Unexpected error while executing '%s'", line)
                print("An internal error occurred; the system state was preserved.")
        print("Dispatch system stopped.")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it."""
        tokens = args
        if not tokens:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        rx, ry, cx, cy = self.inputs.parse_coordinates(tokens)
        if max(rx, ry, cx, cy) > MAP_MAX:
            print(f"Note: coordinates above {MAP_MAX} are clamped to the map edge.")

        result = self.manager.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        print(f"Restaurant grid point: {order.res_pos}")
        print(f"Customer grid point:   {order.cus_pos}")
        print(f"Order #{order.id} created at tick {order.start_time}")

        rider = result["rider"]
        if result["new_rider"] and rider is not None:
            print(
                f"New rider added: yes (Rider #{rider.rider_id}, "
                f"funds now {self.manager.funds})"
            )
        else:
            print("New rider added: no")

        if rider is None:
            print(
                "No rider can take the order right now (no riders or insufficient "
                "funds). It stays queued; use 'tick' to advance time."
            )
            return

        eta = rider.estimated_ticks()
        print(
            f"Assigned to Rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"state {rider.state}, active orders {len(rider.active_orders())}"
        )
        print(f"Estimated time for rider route: {eta} ticks")
        print("Route map:")
        print(
            self.display.render_map(
                self.manager.riders,
                self.manager.active_orders(),
                route=rider.route_preview(),
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        print(self.display.format_status(self.manager.funds, self.manager.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order list."""
        print(self.display.format_orders(self.manager.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider event log."""
        print(self.display.format_rider_log(self.manager.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(
            self.display.render_map(
                self.manager.riders, self.manager.active_orders()
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time."""
        count = self.inputs.parse_positive_int(args, 1)
        for _ in range(count):
            records = self.manager.tick()
            for record in records:
                order = record["order"]
                rider = record["rider"]
                print(f"[tick {self.manager.current_tick}] Order #{order.id} -> Rider #{rider.rider_id}")
        problems = self.manager.verify_state()
        for problem in problems:
            print(f"Warning: {problem}")
        print(
            f"Now at tick {self.manager.current_tick}; "
            f"active orders: {len(self.manager.active_orders())}, "
            f"funds: {self.manager.funds}"
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        self.manager.save_state(path)
        print(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """Print recent command history."""
        recent = self.inputs.recent_history(10)
        if not recent:
            print("No commands yet.")
            return
        for index, line in enumerate(recent, start=1):
            print(f"{index:>3}. {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.manager.stop()


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="JSON file with system parameters")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        manager = init_system(options.config)
    except Exception:  # Startup failure is reported without a traceback to users.
        logger.exception("System initialisation failed")
        print("Failed to initialise the system.")
        return 1
    Application(manager).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
