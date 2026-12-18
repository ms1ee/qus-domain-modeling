"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config path/to/config.json]
"""
from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system

LOG = logging.getLogger("dispatch")

BANNER = "Food Delivery Order Dispatch System (8x8 grid, 800x800 units)"

HELP_TEXT = """Commands:
  start  (a)            Enter an order: restaurant_x restaurant_y customer_x customer_y
  status (t)            Show funds, riders, and their current orders
  orders (o)            Show details for all orders
  riders (r)            Show every rider status change log entry
  map    (m)            Show the ASCII map with riders and active orders
  save   (w) [file]     Save state to JSON (default: dispatch_state.json)
  help   (h, ?)         Show this help
  quit   (q), exit      Exit the program
  !!                    Repeat the previous command
Coordinates must be integers in the range 0-800."""


class DispatchApp:
    """Interactive command loop tying together system, display, and input.

    Attributes:
        system: The SystemManager controlling the simulation.
        inputs: The InputManager handling parsing and history.
        display: The DisplayManager rendering output.
    """

    def __init__(
        self,
        system: SystemManager,
        inputs: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
    ) -> None:
        """Create the application.

        Args:
            system: Initialized system manager.
            inputs: Optional input manager (created if omitted).
            display: Optional display manager (created if omitted).
        """
        self.system = system
        self.inputs = inputs or InputManager()
        self.display = display or DisplayManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the system stops or input ends."""
        print(BANNER)
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                name, args = self.inputs.parse(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self._handlers[name](args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception:
                LOG.exception("Unexpected failure while running '%s'.", name)
                print("Internal error occurred; system state has been preserved.")
        print("Goodbye.")

    def _prompt_coordinates(self) -> List[str]:
        """Ask the user for the four order coordinates."""
        raw = input(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        ).split()
        return raw

    def _cmd_start(self, args: List[str]) -> None:
        """Handle the 'start' command: create, assign, and simulate an order."""
        tokens = args if args else self._prompt_coordinates()
        rx, ry, cx, cy = self.inputs.parse_coordinates(tokens)
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        print(f"Order #{order.id} created.")
        print(
            f"  Restaurant: cell ({rx // 100}, {ry // 100}) "
            f"center {order.res_pos}"
        )
        print(
            f"  Customer:   cell ({cx // 100}, {cy // 100}) "
            f"center {order.cus_pos}"
        )
        if result["new_rider_id"] is not None:
            print(
                f"  New rider added: #{result['new_rider_id']} "
                f"(cost {self.system.config['recruit_cost']}, "
                f"funds now {self.system.funds})"
            )
        else:
            print("  New rider added: no")
        if rider is None:
            print("  No rider is available; the order remains pending.")
            return
        print(
            f"  Assigned rider: #{rider.rider_id} speed={rider.speed} units/tick"
        )
        print(
            f"  Distance: {order.distance:.1f} units, "
            f"time taken: {order.time_taken} ticks, "
            f"completed: {'yes' if result['completed'] else 'no'}"
        )
        print("  Route map (* = route, S = restaurant, C = customer, R = rider):")
        print(
            self.display.render_map(
                riders=[rider],
                orders=[order],
                trail=rider.trail,
            )
        )

    def _cmd_status(self, args: List[str]) -> None:
        """Handle the 'status' command."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Handle the 'orders' command."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Handle the 'riders' command."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Handle the 'map' command."""
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.system.order_manager.active_orders(),
            )
        )

    def _cmd_save(self, args: List[str]) -> None:
        """Handle the 'save' command."""
        path = args[0] if args else "dispatch_state.json"
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def _cmd_help(self, args: List[str]) -> None:
        """Handle the 'help' command."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Handle the 'quit' command."""
        self.system.running = False
        self.system._sync_globals()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=BANNER)
    parser.add_argument("--config", help="Path to a JSON configuration file.")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity for debugging.",
    )
    options = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, options.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(options.config)
    DispatchApp(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
