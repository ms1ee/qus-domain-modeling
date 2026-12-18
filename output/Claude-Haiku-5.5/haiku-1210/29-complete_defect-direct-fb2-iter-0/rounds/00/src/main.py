"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with:  python src/main.py [--config config.json]

Every command (except help, history, quit and exit) advances the simulation
by one tick, which represents one unit of time. The 'tick [n]' command
advances time by n ticks explicitly.
"""

import argparse
import logging
import math
import sys
from typing import Any, Dict, List, Optional

try:  # Command history / arrow keys on platforms that support readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

import globalvar
from config import CONFIG, load_config
from display import DisplayManager
from input_manager import InputError, InputManager
from order_model import grid_index
from path_planner import PathPlanner, Point
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

BANNER = (
    "Food Delivery Dispatch System\n"
    "Type 'help' for a list of commands."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]   (s) Place an order: restaurant then customer x/y (0-800)
  status                (st) Funds, tick, riders and their orders
  orders                (o) Table of all orders
  riders                (r) Event log of every rider status change
  map                   (m) ASCII map of riders, orders and routes
  tick [n]              (t) Advance time by n ticks (default 1)
  save [file]           (w) Save system state as JSON
  history               (hi) Show command history ('!!' repeats last)
  help                  (h, ?) Show this help
  quit | exit           (q, x) Leave the program
Map legend: R rider, S restaurant, C customer, # street, . block, * route."""


class DispatchConsole:
    """Dispatches user commands to the simulation."""

    NO_TICK_COMMANDS = frozenset({"help", "quit", "exit", "history"})

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        inputs: InputManager,
    ) -> None:
        """Wire the console to its collaborators.

        Args:
            system: The system manager.
            display: Rendering helper.
            inputs: Input parser and history.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
        self.planner = PathPlanner()
        self._handlers: Dict[str, Any] = {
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

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until the system is stopped."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.cmd_quit([])
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            extra_ticks = self._run_command(line)
            for _ in range(extra_ticks):
                if not self.system.running:
                    break
                self.system.tick()

    def _run_command(self, line: str) -> int:
        """Execute one command and return how many ticks it consumes."""
        try:
            return self.execute(line)
        except InputError as exc:
            print(f"Input error: {exc}. Type 'help' for usage.")
        except Exception as exc:  # Error recovery: keep the program alive.
            logger.exception("Unexpected failure executing %r", line)
            print(f"Internal error ({exc}); system state has been checked.")
            self.system.check_consistency()
        return 0

    def execute(self, line: str) -> int:
        """Parse and run a command line.

        Args:
            line: Raw command text.

        Returns:
            Number of simulation ticks to run after the command.

        Raises:
            InputError: On invalid commands or arguments.
        """
        command, args = self.inputs.parse_command(line)
        if not command:
            return 0
        ticks = self._handlers[command](args)
        if command in self.NO_TICK_COMMANDS:
            return 0
        if command == "tick":
            return int(ticks)
        return 1

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _route_for_rider(self, rider) -> List[Point]:
        """Return the rider's full planned route starting at its position."""
        destinations: List[Point] = []
        for order in rider.orders:
            if order.status != "delivering":
                destinations.append(order.res_pos)
            destinations.append(order.cus_pos)
        if not destinations:
            return []
        path = self.planner.plan_sequence(rider.position, destinations)
        return [rider.position] + path

    def _routes_all(self) -> List[List[Point]]:
        """Return routes for every rider that currently has orders."""
        routes = []
        for rider in self.system.riders:
            route = self._route_for_rider(rider)
            if len(route) > 1:
                routes.append(route)
        return routes

    def _grid_cell(self, point) -> str:
        """Format the grid cell (column, row) for a coordinate pair."""
        return f"({grid_index(point[0])},{grid_index(point[1])})"

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> int:
        """Place an order and show assignment details and the route map."""
        if args:
            tokens = args
        else:
            typed = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            tokens = typed.split()
        rx, ry, cx, cy = self.inputs.parse_coordinates(tokens)
        result = self.system.place_order((rx, ry), (cx, cy))
        order = result["order"]
        new_rider = result["new_rider"]
        rider = result["assigned_rider"]

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(
            f"Restaurant: input ({rx},{ry}) -> grid cell "
            f"{self._grid_cell((rx, ry))}, centre {order.res_pos}"
        )
        print(
            f"Customer:   input ({cx},{cy}) -> grid cell "
            f"{self._grid_cell((cx, cy))}, centre {order.cus_pos}"
        )
        print(f"Distance (restaurant -> customer): {order.distance} units")
        if new_rider is not None:
            print(
                f"New rider added: yes, Rider #{new_rider.rider_id} "
                f"(funds now {self.system.funds})"
            )
        else:
            print(f"New rider added: no (funds {self.system.funds})")

        if rider is not None:
            route = self._route_for_rider(rider)
            length = self.planner.path_length(rider.position, route[1:])
            eta = self.display.format_eta(length, rider.speed)
            print(
                f"Assigned to Rider #{rider.rider_id} (speed {rider.speed} "
                f"units/tick, estimated {eta} tick(s) to finish)"
            )
            print(
                self.display.render_map(
                    self.system.riders,
                    [order],
                    [route] if len(route) > 1 else [],
                )
            )
        else:
            print("No rider available: order queued until a rider is free.")
        return 0

    def cmd_status(self, args: List[str]) -> None:
        """Print funds, tick, rider count and each rider's state and orders."""
        print(
            self.display.format_status(
                self.system.funds,
                self.system.current_tick,
                self.system.riders,
                len(self.system.order_manager.pending_orders()),
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.format_orders(self.system.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider event log."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders, orders and planned routes."""
        print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.active_orders(),
                self._routes_all(),
            )
        )

    def cmd_tick(self, args: List[str]) -> int:
        """Return the number of ticks requested by the user."""
        count = self.inputs.parse_count(args, default=1)
        print(f"Advancing {count} tick(s).")
        return count

    def cmd_save(self, args: List[str]) -> None:
        """Save the system snapshot to JSON."""
        path = args[0] if args else str(CONFIG["state_file"])
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        items = self.inputs.history
        if not items:
            print("No history yet.")
            return
        for index, item in enumerate(items, start=1):
            print(f"{index:>4}  {item}")

    def cmd_help(self, args: List[str]) -> None:
        """Print command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.system.stop()
        print("Goodbye.")


def configure_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure logging to a file so the console stays uncluttered.

    Args:
        debug: Enable DEBUG level when True, otherwise INFO.
        log_file: Destination log file path (None disables file logging).
    """
    level = logging.DEBUG if debug else logging.INFO
    handlers = []
    if log_file:
        try:
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError as exc:
            print(f"Warning: cannot open log file {log_file}: {exc}")
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json", help="JSON config file")
    parser.add_argument("--log-file", default="dispatch.log", help="log file path")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    configure_logging(args.debug, args.log_file)
    load_config(args.config)
    init_system()

    console = DispatchConsole(SystemManager(), DisplayManager(), InputManager())
    try:
        console.run()
    except Exception:  # Last-resort recovery so the process exits cleanly.
        logger.exception("Fatal error in main loop")
        print("A fatal error occurred. See the log file for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
