"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py [--config config.json] [--debug]
"""

import argparse
import logging
import math
import sys
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from path_planner import DEFAULT_PLANNER
from system import SystemManager, init_system

logger = logging.getLogger("food_delivery")

BANNER = "Food Delivery Order Dispatch System - type 'help' for commands."
DEFAULT_SAVE_FILE = "simulation_state.json"
MAX_TICKS_PER_COMMAND = 10000


class App:
    """Interactive command loop tying together system, input and display."""

    def __init__(self, system: SystemManager,
                 display: Optional[DisplayManager] = None,
                 inp: Optional[InputManager] = None) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            display: Optional display manager (created if omitted).
            inp: Optional input manager (created if omitted).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.inp = inp or InputManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> int:
        """Run the main loop until the system stops or input ends.

        Returns:
            Process exit code (0 on normal exit).
        """
        print(BANNER)
        while self.system.is_running:
            try:
                line = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except RuntimeError as exc:
                print(f"Operation failed: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected error while handling '%s'", line)
                print("Unexpected internal error; the system state was preserved. See log.")
        print("Goodbye.")
        return 0

    def execute(self, line: str) -> None:
        """Parse and run a single command line.

        Args:
            line: Raw command text.
        """
        command, args = InputManager.parse_command(line)
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def _cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order, then show the route map."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = InputManager.parse_coordinates(
                self.inp.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ").split())

        order, rider, new_rider = self.system.submit_order(coords)
        restaurant = order.restaurant
        customer = order.customer

        route = DEFAULT_PLANNER.plan(rider.position, restaurant) + \
            DEFAULT_PLANNER.plan(restaurant, customer)
        estimated = math.ceil(len(route) / rider.speed) if route else 0

        print(f"Order {order.id} accepted at tick {order.start_time}.")
        print(f"  Restaurant grid point: {restaurant}")
        print(f"  Customer grid point:   {customer}")
        print(f"  Order distance: {order.distance} units")
        print(f"  New rider added: {'yes (rider ' + str(rider.rider_id) + ')' if new_rider else 'no'}")
        print(f"  Assigned rider: {rider.rider_id}")
        print("  " + self.display.render_route(rider, route, estimated))
        print(self.display.render_map(self.system.riders, self.system.orders, route))

    def _cmd_status(self, _args: List[str]) -> None:
        """Show funds, tick and every rider's state."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, _args: List[str]) -> None:
        """Show every order and its metrics."""
        print(self.display.render_orders(self.system.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Show all recorded rider status changes."""
        print(self.display.render_riders(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Show the current ASCII map."""
        print(self.display.render_map(self.system.riders, self.system.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock."""
        count = InputManager.parse_positive_int(args, 1, MAX_TICKS_PER_COMMAND)
        self.system.step(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save state to {path}: {exc}") from None
        print(f"State saved to {path}.")

    def _cmd_history(self, _args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.inp.command_history:
            print("No commands entered yet.")
            return
        for index, entry in enumerate(self.inp.command_history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters (initial_funds, rider_cost, max_riders)")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        system = init_system(args.config)
    except Exception:  # noqa: BLE001
        logger.exception("System initialisation failed")
        return 1
    return App(system).run()


if __name__ == "__main__":
    sys.exit(main())
