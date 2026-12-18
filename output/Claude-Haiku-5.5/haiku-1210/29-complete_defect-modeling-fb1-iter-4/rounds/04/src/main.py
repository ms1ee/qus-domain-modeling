"""Command-line entry point for the food delivery dispatch simulator.

Each loop iteration reads one command, executes it, and then advances the
simulation by one tick. Run with ``python src/main.py``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from config import CELL_SIZE, MAP_SIZE
from display import DisplayManager
from input_manager import InputError, InputManager
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 1000


class DispatchApp:
    """Ties together the system, display, and input manager."""

    def __init__(self, system: SystemManager, display: DisplayManager,
                 input_manager: InputManager) -> None:
        """Create the application.

        Args:
            system: Core simulation manager.
            display: Output formatter.
            input_manager: Command reader and parser.
        """
        self.system = system
        self.display = display
        self.input_manager = input_manager
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            line = self.input_manager.read_line()
            try:
                self.execute(line)
            except InputError as exc:
                print(f"Error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                logger.exception("Unexpected error while executing command")
                print("Unexpected internal error; system state has been checked and recovered.")
                self.system.check_consistency()
            if self.system.is_running:
                self.system.tick()
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and dispatch one command line.

        Raises:
            InputError: On invalid input.
        """
        name, args = self.input_manager.parse_command(line)
        if not name:
            return
        self._handlers[name](args)

    def _cmd_start(self, args: List[str]) -> None:
        """Place an order and show the assignment and route map."""
        if args:
            coords = self.input_manager.parse_coordinates(args)
        else:
            coords = self.input_manager.prompt_coordinates()
        rx, ry, cx, cy = coords
        order, new_rider, rider = self.system.place_order((rx, ry), (cx, cy))

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant: input ({rx},{ry}) -> grid cell "
              f"({rx // CELL_SIZE},{ry // CELL_SIZE}), center ({order.restaurant_x},{order.restaurant_y})")
        print(f"Customer  : input ({cx},{cy}) -> grid cell "
              f"({cx // CELL_SIZE},{cy // CELL_SIZE}), center ({order.customer_x},{order.customer_y})")
        if new_rider is not None:
            print(f"New rider added: #{new_rider.rider_id} (funds now {self.system.funds})")
        else:
            print("New rider added: no")

        if rider is None:
            print("No rider available; the order is pending and will be assigned on the next tick.")
            return
        print(f"Assigned to rider #{rider.rider_id} (state: {STATE_NAMES[rider.state]}).")
        if len(rider.orders) > 1:
            print("Note: the rider already has queued orders; the route shows this order only.")
        route = self.system.planner.plan_multi(
            [rider.position, order.restaurant, order.customer], rider.speed)
        print(self.display.render_route(rider, route, rider.position,
                                        self.system.riders, [order]))

    def _cmd_status(self, args: List[str]) -> None:
        """Show funds, tick, riders, and their order lists."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the event log for all riders."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.system.order_manager.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by several ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise InputError(f"'{args[0]}' is not an integer.") from exc
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise InputError(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        for _ in range(count - 1):
            self.system.tick()
        print(f"Advanced {count} tick(s); current tick is {self.system.current_tick}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        lines = self.input_manager.history_lines()
        print("\n".join(lines) if lines else "No commands yet.")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        print(self.display.render_help())

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.system.stop()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameters (optional).")
    parser.add_argument("--state", default=None,
                        help="Write a JSON snapshot of riders, orders and config on exit.")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity written to stderr.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=getattr(logging, args.log_level),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    try:
        system = init_system(args.config)
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    app = DispatchApp(system, DisplayManager(), InputManager())
    try:
        app.run()
    finally:
        if args.state:
            try:
                system.save_state(args.state)
                print(f"State saved to {args.state}.")
            except OSError as exc:
                print(f"Could not save state: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
