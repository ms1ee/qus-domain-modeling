"""Command-line entry point for the Food Delivery Order Dispatch System.

Each iteration of the main loop reads one command, executes it, and then
advances simulated time by one tick (riders move and pending orders are
re-evaluated).
"""

from __future__ import annotations

import argparse
import logging
import math
import os
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"

HELP_TEXT = """Commands (shortcut in parentheses):
  start (s) [rx ry cx cy]  Submit an order: restaurant then customer coordinates (0-800)
  status (st)              Show funds, riders and their orders
  orders (o)               Show all orders with timing and distance data
  riders (r)               Show every rider status change log
  map (m)                  Show the ASCII map with riders and orders
  tick (t) [n]             Advance simulated time by n ticks (default 1)
  check (c)                Run a system state consistency check and repair
  save (sv) [path]         Save state to JSON (default dispatch_state.json)
  history (hist)           Show command history
  !!                       Repeat the previous command
  help (h)                 Show this help
  quit (q) / exit          Leave the program"""


class Application:
    """Binds the system, order, display and input components together."""

    def __init__(
        self,
        system: SystemManager,
        orders: OrderManager,
        display: DisplayManager,
        inp: InputManager,
    ) -> None:
        """Store collaborators.

        Args:
            system: System manager (funds, riders, time).
            orders: Order manager (creation and assignment).
            display: Display manager (text and map output).
            inp: Input manager (command parsing).
        """
        self.system = system
        self.orders = orders
        self.display = display
        self.inp = inp
        self._commands = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "check": self._cmd_check,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the system stops."""
        print("Food Delivery Order Dispatch System. Type 'help' for commands.")
        while self.system.is_running():
            try:
                command, args = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.shutdown()
                break
            try:
                self.execute(command, args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # error recovery: keep the session alive
                logger.exception("Unexpected error while executing %s", command)
                print("Unexpected internal error; attempting state recovery.")
                self._recover()
            if self.system.is_running():
                try:
                    self.advance(1)
                except Exception:
                    logger.exception("Error during tick")
                    self._recover()

    def advance(self, steps: int) -> None:
        """Advance simulated time, re-evaluating pending orders each tick."""
        for _ in range(steps):
            self.system.tick(1)
            _, new_riders = self.orders.process_pending()
            for rider in new_riders:
                logger.info("Rider %s recruited automatically", rider.rider_id)

    def _recover(self) -> None:
        """Run state repair after an unexpected failure."""
        fixes = self.system.repair_state()
        for fix in fixes:
            logger.warning("Repair: %s", fix)

    def execute(self, command: str, args: List[str]) -> None:
        """Dispatch a parsed command to its handler."""
        if command == "":
            self.advance(1)
            return
        if command == "unknown":
            print(f"Unknown command: {args[0]}. Type 'help' for commands.")
            return
        handler = self._commands.get(command)
        if handler is None:
            print(f"Command not implemented: {command}")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Handle ``start``: submit an order and report the assignment."""
        coords = self.inp.request_coordinates(args)
        result = self.orders.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        order = result["order"]
        rider = result["rider"]
        route_points = []
        est_ticks: Optional[int] = None
        if rider is not None:
            stops = [order.res_pos, order.cus_pos]
            route_points = [rider.position] + PathPlanner.plan_sequence(rider.position, stops)
            length = PathPlanner.route_length(rider.position, route_points[1:])
            est_ticks = math.ceil(length / rider.speed) if rider.speed else None
        print(
            self.display.render_start_summary(
                result,
                self.system.riders,
                self.orders.orders,
                route_points,
                est_ticks,
            )
        )

    def _cmd_status(self, args: List[str]) -> None:
        """Handle ``status``."""
        print(
            self.display.render_status(
                self.system.funds,
                self.system.riders,
                self.system.current_tick,
                len(self.orders.pending),
            )
        )

    def _cmd_orders(self, args: List[str]) -> None:
        """Handle ``orders``."""
        print(self.display.render_orders(self.orders.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Handle ``riders``."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Handle ``map``."""
        print(self.display.render_map(self.system.riders, self.orders.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Handle ``tick [n]``."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count") from None
            if not 1 <= steps <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        self.advance(steps)
        print(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}")

    def _cmd_check(self, args: List[str]) -> None:
        """Handle ``check``: report issues and repair them."""
        issues = self.system.check_consistency()
        if not issues:
            print("System state is consistent.")
            return
        print("Issues found:")
        for issue in issues:
            print(f"  - {issue}")
        for fix in self.system.repair_state():
            print(f"  * repaired: {fix}")

    def _cmd_save(self, args: List[str]) -> None:
        """Handle ``save [path]``."""
        path = args[0] if args else DEFAULT_STATE_PATH
        if self.system.save_state(path):
            print(f"State saved to {os.path.abspath(path)}")
        else:
            print(f"Could not write state to {path}")

    def _cmd_history(self, args: List[str]) -> None:
        """Handle ``history``."""
        print(self.inp.show_history())

    def _cmd_help(self, args: List[str]) -> None:
        """Handle ``help``."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Handle ``quit`` / ``exit``."""
        self.system.shutdown()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_PATH,
        help="JSON configuration file (optional)",
    )
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config_path = args.config if os.path.exists(args.config) else None
    system = init_system(config_path)
    app = Application(
        system=system,
        orders=OrderManager(system),
        display=DisplayManager(),
        inp=InputManager(),
    )
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
