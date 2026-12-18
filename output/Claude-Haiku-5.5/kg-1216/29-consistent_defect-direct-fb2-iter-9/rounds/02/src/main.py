"""Command-line entry point for the food delivery dispatch simulator.

Run from the ``src`` directory:
    python main.py [--config config.json] [--debug] [--log-file dispatch.log]
"""

import argparse
import logging
import math
import sys
from typing import Callable, Dict, List, Optional

import constants as c
import persistence
import system
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Grid: 800x800 units, 8x8 cells. Type 'help' for commands."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates
                            (0-1000). Prompts if no coordinates are given.
  status               (st) Show system funds and every rider's status.
  orders               (o)  Show all orders with distance, time and rider.
  riders               (r)  Show every rider status-change event log.
  map                  (m)  Show the 16x16 ASCII map of riders and orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [file]          (sv) Save state to a JSON file.
  history              (hi) Show command history.
  !! / !n                   Repeat the last command / the n-th history entry.
  help                 (h)  Show this help.
  quit | exit          (q)  Leave the simulator.
"""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(
        self,
        reader: Callable[[str], str] = input,
        writer: Callable[..., None] = print,
    ) -> None:
        """Create the application.

        Args:
            reader: Function used to read a line of input.
            writer: Function used to print output.
        """
        self.sys = SystemManager()
        self.orders = OrderManager()
        self.inp = InputManager()
        self.reader = reader
        self.out = writer
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    # Main loop ------------------------------------------------------------
    def run(self) -> None:
        """Run the command loop until the system stops."""
        self.out(BANNER)
        while self.sys.is_running():
            try:
                text = self.inp.read("> ", self.reader)
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.sys.stop()
                break
            except InputError as exc:
                self.out(f"Error: {exc}")
                continue
            if not text:
                continue
            try:
                name, args = self.inp.parse(text)
            except InputError as exc:
                self.out(f"Error: {exc}")
                continue
            try:
                self._handlers[name](args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                logger.exception("Command '%s' failed", name)
                self.out("An unexpected error occurred; the system state was preserved.")

    # Helpers --------------------------------------------------------------
    def _prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for four coordinates. Blank input cancels."""
        prompt = (
            "Enter restaurant_x restaurant_y customer_x customer_y "
            f"({c.INPUT_MIN}-{c.INPUT_MAX}, blank to cancel): "
        )
        while True:
            text = self.inp.read(prompt, self.reader)
            if not text:
                return None
            try:
                return InputManager.parse_coordinates(text.split())
            except InputError as exc:
                self.out(f"Invalid input: {exc}")

    # Commands -------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the planned route."""
        if args:
            values = InputManager.parse_coordinates(args)
        else:
            values = self._prompt_coordinates()
            if values is None:
                self.out("Order cancelled.")
                return

        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        riders_before = len(self.sys.riders())
        order = self.orders.create_order(restaurant, customer)
        rider = self.orders.assign_order(order)

        self.out(
            f"Order #{order.id}: restaurant {order.res_pos}, customer {order.cus_pos}"
        )
        if len(self.sys.riders()) > riders_before:
            new_rider = self.sys.riders()[-1]
            self.out(
                f"New rider #{new_rider.rider_id} added "
                f"(cost {c.RECRUIT_COST}, funds now {self.sys.funds()})."
            )
        if rider is None:
            self.out(
                f"No rider available (funds {self.sys.funds()}). The order is "
                "queued and will be dispatched when a rider frees up; use 'tick'."
            )
            return

        points = PathPlanner.full_route(
            rider.position, order.res_pos, order.cus_pos,
            [r.position for r in self.sys.riders() if r is not rider],
        )
        length = PathPlanner.route_length(points)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        self.out(DisplayManager.render_order_details(order, rider, eta, length))
        self.out(DisplayManager.render_map(riders=[rider], orders=[order], route=points))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds and the status of every rider."""
        self.out(DisplayManager.render_status(self.sys.funds(), self.sys.riders()))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details of every order."""
        self.out(DisplayManager.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change event log of every rider."""
        self.out(DisplayManager.render_rider_log(self.sys.riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(
            DisplayManager.render_map(
                riders=self.sys.riders(),
                orders=self.orders.active_orders(),
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock and report notable events."""
        steps = InputManager.parse_count(args, default=1)
        for _ in range(steps):
            active_before = {o.id for o in self.orders.active_orders()}
            tick = self.sys.advance()
            dispatched = self.orders.dispatch_pending()
            completed = [
                o.id for o in self.orders.all_orders()
                if o.status == c.ORDER_COMPLETED and o.id in active_before
            ]
            if steps == 1 or completed or dispatched:
                parts = [f"tick {tick}"]
                if dispatched:
                    parts.append(
                        "dispatched " + ", ".join(
                            f"order #{oid}->rider #{rid}" for oid, rid in dispatched
                        )
                    )
                if completed:
                    parts.append(
                        "delivered " + ", ".join(f"#{oid}" for oid in completed)
                    )
                self.out(" | ".join(parts))
        if steps > 1:
            self.out(
                f"Advanced {steps} ticks. Funds: {self.sys.funds()}. "
                f"Pending orders: {len(self.orders.pending_orders())}."
            )

    def cmd_save(self, args: List[str]) -> None:
        """Persist the current state to a JSON file."""
        path = args[0] if args else c.DEFAULT_STATE_FILE
        try:
            persistence.save_state(path)
        except OSError as exc:
            self.out(f"Could not save state to '{path}': {exc}")
            return
        self.out(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.inp.history:
            self.out("History is empty.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Exit the simulator."""
        self.sys.stop()
        self.out("Goodbye.")


def _configure_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure logging to stderr and optionally to a file."""
    level = logging.DEBUG if debug else logging.WARNING
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", help="write log output to this file")
    args = parser.parse_args(argv)

    _configure_logging(args.debug, args.log_file)

    if args.config:
        try:
            applied = persistence.load_config(args.config)
            print(f"Loaded configuration: {applied}")
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration ({exc}); using defaults.")

    system.init_system()
    DispatchApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
