"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Each loop iteration reads one command. Commands that move time forward
('start', 'tick [n]' and an empty line) advance the simulation by ticks.
Read-only commands ('status', 'orders', 'riders', 'map', 'history', 'help')
do not advance time.

Run with:  python src/main.py [--config config.json] [--state dispatch_state.json]
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from input_manager import InputManager, ValidationError
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

DEFAULT_CONFIG = "config.json"
DEFAULT_STATE = "dispatch_state.json"
DEFAULT_LOG = "dispatch.log"

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Place an order: restaurant then customer (0-1000).
                        Prompts for the four values if omitted.
  status (st)           Funds, riders, their locations, states and orders.
  orders (o)            All orders with start time, locations, distance,
                        time taken and assigned rider.
  riders (r)            Every recorded status change of every rider.
  map (m)               ASCII map with riders, restaurants and customers.
  tick [n] (t)          Advance the simulation by n ticks (default 1).
  <Enter>               Advance the simulation by one tick.
  history (hist)        Show recent commands. '!!' repeats the last command.
  help (h, ?)           Show this help.
  quit (q) / exit (x)   Save state and exit.
"""


class DispatchApp:
    """Interactive controller that wires the modules together."""

    def __init__(self, config_path: Optional[str] = None,
                 state_path: Optional[str] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output: Optional[Callable[[str], None]] = None) -> None:
        """Initialize the system and the command handlers.

        Args:
            config_path: Optional JSON configuration file.
            state_path: File where the state is saved on exit (None disables).
            input_func: Optional replacement for ``input``.
            output: Optional replacement for ``print``.
        """
        self.output: Callable[[str], None] = output or print
        init_system(config_path)
        self.system = SystemManager()
        self.display = DisplayManager()
        self.inputs = InputManager(input_func=input_func)
        self.state_path = state_path
        self._handlers: Dict[str, Callable[[List[str]], int]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the command loop until the system stops."""
        self.output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            line = self.inputs.read_line()
            ticks = self.execute(line)
            if ticks > 0 and self.system.running:
                self.advance(ticks)

    def execute(self, line: str) -> int:
        """Execute one command line.

        Args:
            line: Raw user input.

        Returns:
            Number of simulation ticks the command requests.
        """
        try:
            command, args = self.inputs.parse(line)
        except ValidationError as exc:
            self.output(f"Input error: {exc}")
            return 0
        if not command:
            return 1
        handler = self._handlers.get(command)
        if handler is None:
            self.output(f"Unknown command '{command}'. Type 'help' for the command list.")
            return 0
        try:
            return handler(args)
        except ValidationError as exc:
            self.output(f"Input error: {exc}")
            return 0
        except Exception as exc:  # error recovery: keep the simulation alive
            logger.exception("Command '%s' failed", command)
            self.output(f"Unexpected error while running '{command}': {exc}. Recovering state...")
            for fix in self.system.recover():
                self.output(f"  recovered: {fix}")
            return 0

    def advance(self, ticks: int) -> None:
        """Advance the simulation by ``ticks`` ticks.

        Args:
            ticks: Number of ticks to run.
        """
        for _ in range(ticks):
            for message in self.system.tick():
                self.output(f"Warning: {message}")
            if not self.system.running:
                break
        if ticks > 1:
            self.output(f"Advanced {ticks} tick(s); simulation time is now {self.system.tick_count}.")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _stops_for(rider: Rider) -> List[tuple]:
        """Return the ordered stops a rider still has to visit.

        Args:
            rider: The rider whose queue is inspected.

        Returns:
            List of (x, y) stops: restaurant (unless already picked up) then
            customer for each active order.
        """
        stops: List[tuple] = []
        for order in rider.active_orders():
            if order.status != "delivering":
                stops.append(order.res_pos)
            stops.append(order.cus_pos)
        return stops

    def _active_points(self):
        """Return (restaurants, customers) for all incomplete orders."""
        restaurants = []
        customers = []
        for order in self.system.order_manager.all_orders():
            if order.is_completed:
                continue
            if order.status != "delivering":
                restaurants.append(order.res_pos)
            customers.append(order.cus_pos)
        return restaurants, customers

    # ------------------------------------------------------------------ #
    # Command handlers (each returns the number of ticks to advance)
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> int:
        """Create an order, recruit/assign a rider and show the route.

        Args:
            args: Optional four coordinate tokens.

        Returns:
            1 tick when an order was created, otherwise 0.
        """
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates(self.output)
        if coords is None:
            self.output("Order entry cancelled.")
            return 0

        rx, ry, cx, cy = coords
        order = self.system.order_manager.create_order((rx, ry), (cx, cy))
        recruited, assigned = self.system.dispatch()
        rider = next((r for o, r in assigned if o is order), None)

        self.output(f"Order #{order.id} created at tick {order.start_time}.")
        self.output(f"  Restaurant input {self.display.format_position(order.raw_res_pos)} "
                    f"-> grid {self.display.format_position(order.res_pos)}")
        self.output(f"  Customer   input {self.display.format_position(order.raw_cus_pos)} "
                    f"-> grid {self.display.format_position(order.cus_pos)}")
        self.output(f"  Distance: {order.distance}")
        if recruited:
            self.output(f"  New riders added: {recruited} (cost {recruited * 500}, "
                        f"funds now {self.system.funds})")
        else:
            self.output("  No new rider added.")

        if rider is None:
            self.output(f"  Order #{order.id} is pending: no rider is available "
                        f"(funds {self.system.funds}; riders are recruited at 300+ funds).")
            return 1

        stops = self._stops_for(rider)
        route = PathPlanner.plan_route(rider.position, stops, rider.speed)
        eta = PathPlanner.count_ticks(rider.position, stops, rider.speed)
        self.output(f"  Assigned rider: #{rider.rider_id} (status {rider.state_name}, "
                    f"location {self.display.format_position(rider.position)})")
        self.output(f"  Rider speed: {rider.speed} units/tick")
        self.output(f"  Estimated time to finish all queued stops: {eta} tick(s)")
        restaurants, customers = self._active_points()
        self.output(self.display.render_map(
            rider_positions=[rider.position],
            restaurants=restaurants,
            customers=customers,
            route=route,
        ))
        return 1

    def cmd_status(self, args: List[str]) -> int:
        """Print the system status snapshot."""
        self.output(self.display.format_status(
            self.system.funds,
            self.system.riders,
            len(self.system.pending_orders()),
            self.system.tick_count,
        ))
        return 0

    def cmd_orders(self, args: List[str]) -> int:
        """Print all orders."""
        self.output(self.display.format_orders(self.system.order_manager.all_orders()))
        return 0

    def cmd_riders(self, args: List[str]) -> int:
        """Print the status-change log of every rider."""
        self.output(self.display.format_rider_logs(self.system.riders))
        return 0

    def cmd_map(self, args: List[str]) -> int:
        """Print the ASCII map with all riders and active orders."""
        restaurants, customers = self._active_points()
        self.output(self.display.render_map(
            rider_positions=[rider.position for rider in self.system.riders],
            restaurants=restaurants,
            customers=customers,
        ))
        return 0

    def cmd_tick(self, args: List[str]) -> int:
        """Advance the simulation by the requested number of ticks."""
        return InputManager.parse_tick_count(args)

    def cmd_history(self, args: List[str]) -> int:
        """Print recent command history."""
        if not self.inputs.history:
            self.output("No command history.")
            return 0
        for index, line in enumerate(self.inputs.history, start=1):
            self.output(f"  {index:>3}  {line}")
        return 0

    def cmd_help(self, args: List[str]) -> int:
        """Print the command help text."""
        self.output(HELP_TEXT)
        return 0

    def cmd_quit(self, args: List[str]) -> int:
        """Stop the simulation and save the state if configured."""
        self.system.stop()
        if self.state_path:
            if self.system.save_state(self.state_path):
                self.output(f"State saved to {self.state_path}.")
            else:
                self.output("Warning: state could not be saved.")
        self.output("Goodbye.")
        return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to sys.argv).

    Returns:
        Parsed namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default=DEFAULT_CONFIG,
                        help="JSON configuration file (used if it exists).")
    parser.add_argument("--state", default=DEFAULT_STATE,
                        help="file to save the final state to on exit.")
    parser.add_argument("--no-save", action="store_true",
                        help="do not save state on exit.")
    parser.add_argument("--log", default=DEFAULT_LOG, help="log file path.")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args(argv)


def configure_logging(log_path: str, level: str) -> None:
    """Configure logging to a file, falling back to stderr.

    Args:
        log_path: Log file path.
        level: Logging level name.
    """
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        logging.basicConfig(filename=log_path, level=getattr(logging, level), format=fmt)
    except OSError:
        logging.basicConfig(stream=sys.stderr, level=getattr(logging, level), format=fmt)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(args.log, args.log_level)
    config_path = args.config if os.path.exists(args.config) else None
    state_path = None if args.no_save else args.state
    app = DispatchApp(config_path=config_path, state_path=state_path)
    try:
        app.run()
    except KeyboardInterrupt:
        print()
        app.system.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
