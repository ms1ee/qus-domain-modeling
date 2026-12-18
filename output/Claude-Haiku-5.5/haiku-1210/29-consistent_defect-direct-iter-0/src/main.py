"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import os
import sys
from typing import Callable, List, Optional

import globalvar
import system
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES

CONFIG_PATH = system.DEFAULT_CONFIG_PATH
STATE_PATH = system.DEFAULT_STATE_PATH

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Place an order (restaurant then customer, 0-1000)
  status               [st] Funds, riders, states and order lists
  orders               [o]  Details for all orders
  riders               [r]  Status-change log for all riders
  map                  [m]  ASCII map with riders and active orders
  tick [n]             [t]  Advance simulated time by n ticks (default 1)
  save [path]               Save state to a JSON file
  history                   Show command history (!! repeats last, !n repeats n)
  help                 [h]  Show this help
  quit                 [q]  Exit (also: exit)"""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Initialize the system and all managers.

        Args:
            reader: Line reader (injectable for testing).
            writer: Output function (injectable for testing).
        """
        self.out = writer
        self.system = system.init_system()
        params = system.load_parameters(CONFIG_PATH)
        if params:
            self.system.apply_parameters(params)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager(reader, writer)
        self.logger = logging.getLogger("dispatch.app")

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        self.out("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        self.out("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                self.out("\nExiting.")
                break
            except CommandError as exc:
                self.out(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                self.handle(line)
            except CommandError as exc:
                self.out(f"Error: {exc}")
            except Exception:
                self.logger.exception("Unexpected error while handling '%s'", line)
                self.out("An internal error occurred; the system state was preserved. "
                         "Details were written to the log.")
            if not self.system.running:
                break

    def handle(self, line: str) -> None:
        """Parse and execute one command line.

        Args:
            line: Raw command text.
        """
        command, args = InputManager.parse(line)
        if command == "":
            return
        if command == "start":
            self.cmd_start(args)
        elif command == "status":
            self.out(self.display.render_status(self.system))
        elif command == "orders":
            self.out(self.display.render_orders(self.orders.orders))
        elif command == "riders":
            self.out(self.display.render_rider_log(self.system.riders))
        elif command == "map":
            self.out(self.display.render_map(self.system.riders,
                                             self.orders.orders))
        elif command == "tick":
            self.cmd_tick(args)
        elif command == "save":
            path = args[0] if args else STATE_PATH
            saved = self.system.save_state(path)
            self.out(f"State saved to {saved}")
        elif command == "history":
            if not self.inp.history:
                self.out("History is empty.")
            for index, entry in enumerate(self.inp.history, start=1):
                self.out(f"{index:>3}  {entry}")
        elif command == "help":
            self.out(HELP_TEXT)
        elif command == "quit":
            self.system.stop()
            self.out("Goodbye.")

    # -------------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order, then display the assigned route.

        Args:
            args: Either four coordinate tokens, or none to be prompted.
        """
        if args:
            coords: Optional[List[int]] = InputManager.parse_coordinates(args)
        else:
            coords = self.inp.prompt_coordinates()
            if coords is None:
                self.out("Order cancelled.")
                return
        rx, ry, cx, cy = coords
        order = self.orders.create_order((rx, ry), (cx, cy))
        rider, recruited = self.orders.dispatch(order)

        self.out(f"Order #{order.id} created.")
        self.out(f"Restaurant: input ({rx}, {ry}) -> grid {order.res_pos}")
        self.out(f"Customer:   input ({cx}, {cy}) -> grid {order.cus_pos}")
        if recruited:
            new_rider = self.system.riders[-1]
            self.out(f"New rider added: #{new_rider.rider_id} "
                     f"(cost 500, funds now {self.system.funds})")
        if rider is None:
            self.out(f"No rider available; order #{order.id} stays pending "
                     f"(funds {self.system.funds}).")
            return

        route = PathPlanner.plan_route(rider.position, [order.res_pos, order.cus_pos])
        self.out(f"Assigned to rider #{rider.rider_id} at {rider.position} "
                 f"[{STATE_NAMES[rider.state]}]")
        self.out(self.display.render_route_summary(rider, route))
        self.out(self.display.render_map(riders=[rider], orders=[order],
                                         route=[rider.position] + route))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time and dispatch any pending orders.

        Args:
            args: Optional tick count.
        """
        count = InputManager.parse_count(args)
        completed_before = len(self.orders.completed_orders())
        self.system.run_ticks(count)
        assigned = self.orders.retry_pending()
        completed = len(self.orders.completed_orders()) - completed_before
        self.out(f"Advanced {count} tick(s); simulated time is now {self.system.tick}.")
        self.out(f"Funds: {self.system.funds} | Riders: {len(self.system.riders)} | "
                 f"Orders completed this step: {completed} | "
                 f"Pending orders assigned: {assigned}")
        issues = self.system.check_consistency()
        for issue in issues:
            self.out(f"Warning: {issue}")


def _configure_logging() -> None:
    """Configure logging; set DISPATCH_LOG=DEBUG to see debug output."""
    level_name = os.environ.get("DISPATCH_LOG", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    _configure_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
