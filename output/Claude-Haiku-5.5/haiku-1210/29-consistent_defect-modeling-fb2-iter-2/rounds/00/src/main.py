"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import sys
from typing import Callable, Dict, List, Optional

from constants import (DEFAULT_SAVE_PATH, MAX_MANUAL_TICKS, MAX_RUN_TICKS,
                       ORDER_COMPLETED, ORDER_PENDING)
from display_manager import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "=====================================================\n"
    " Food Delivery Order Dispatch System - simulator\n"
    " Type 'help' for commands, 'quit' to exit.\n"
    "=====================================================")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer, 0-1000).
                       Prompts for coordinates if none are given.
  status               Show funds, riders and their order lists.
  orders               Show all orders with timing and rider data.
  riders               Show every rider status-change event.
  map                  Show the ASCII street map.
  tick [n]             Advance the simulation by n ticks (default 1).
  run                  Advance until all orders are finished.
  save [path]          Save state to JSON (default dispatch_state.json).
  history              Show previously entered commands.
  help                 Show this help text.
  quit / exit          Leave the program.
Shortcuts: s=start st=status o=orders ri=riders m=map t=tick r=run
           sv=save hist=history h/?=help q/x=quit/exit, !! repeats last."""


class DispatchApp:
    """Interactive application wiring the system, display and input layers.

    Attributes:
        system: The SystemManager holding global state.
        inputs: Command reader and validator.
        display: Text and map renderer.
        planner: Route planner used to preview order routes.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        self.system: SystemManager = init_system(config_path)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "run": self._cmd_run,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        print(BANNER)
        while self.system.is_running:
            try:
                line = self.inputs.read_command("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:
                logger.exception("Unexpected error handling %r", line)
                print("An internal error occurred; the system state was "
                      "preserved. Details were written to dispatch.log.")
        print("Session ended.")

    def execute(self, line: str) -> None:
        """Parse and run a single command line."""
        command, args = self.inputs.parse(line)
        self._handlers[command](args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and preview its route."""
        tokens = args if args else self.inputs.read_command(
            "coords (rx ry cx cy)> ").split()
        rx, ry, cx, cy = self.inputs.parse_coordinates(tokens)
        order = self.system.order_manager.create_order((rx, ry), (cx, cy))
        recruited, _assigned = self.system.dispatch_pending()

        print(f"Order #{order.id} accepted at time {self.system.current_time}.")
        print(f"Grid coordinates -> restaurant: ({order.restaurant_x}, "
              f"{order.restaurant_y}), customer: ({order.customer_x}, "
              f"{order.customer_y})")
        if recruited:
            ids = ", ".join(f"#{r.rider_id}" for r in recruited)
            print(f"New rider(s) added: {ids}. Funds remaining: "
                  f"{self.system.funds}")
        else:
            print("No new rider added.")

        if order.status == ORDER_PENDING:
            print("No rider is available; the order is queued and will be "
                  "retried on the next tick.")
            return

        rider = self.system.get_rider(order.rider_id)
        route = self.planner.plan_full_route(
            rider.position, order.restaurant_pos, order.customer_pos)
        points = [rider.position] + route
        distance = self.planner.route_length(rider.position, route)
        eta = math.ceil(distance / rider.speed) if rider.speed else 0
        print(f"Assigned to Rider #{rider.rider_id} "
              f"(speed {rider.speed} units/tick)")
        queued = len(rider.active_orders()) - 1
        if queued > 0:
            print(f"Note: rider already has {queued} active order(s); this "
                  "order is queued after them.")
        print(f"Route length: {distance} units, estimated time: {eta} tick(s)")
        print(self.display.render_map(self.system.riders, [order], points))
        print("Use 'tick [n]' or 'run' to advance the simulation.")

    def _cmd_status(self, args: List[str]) -> None:
        """Show funds, rider count and each rider's state and orders."""
        print(self.display.render_status(
            self.system.funds, self.system.riders,
            len(self.system.order_manager.pending_orders),
            self.system.current_time))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show every order with timing, distance and rider data."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the recorded status-change history of all riders."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.system.order_manager.orders
                  if o.status != ORDER_COMPLETED]
        print(self.display.render_map(self.system.riders, active))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self.inputs.parse_int(args[0], "Tick count")
            if not 1 <= count <= MAX_MANUAL_TICKS:
                raise InputError(
                    f"Tick count must be between 1 and {MAX_MANUAL_TICKS}.")
        before = len(self.system.order_manager.completed_orders())
        for _ in range(count):
            self.system.tick()
        finished = len(self.system.order_manager.completed_orders()) - before
        print(f"Advanced {count} tick(s). Time now: {self.system.current_time}."
              f" Orders completed: {finished}."
              f" Unfinished work: {self.system.has_unfinished_work()}.")

    def _cmd_run(self, args: List[str]) -> None:
        """Advance until every order is finished (bounded)."""
        ticks = self.system.run_until_done(MAX_RUN_TICKS)
        if self.system.has_unfinished_work():
            print(f"Stopped after {ticks} tick(s) with unfinished orders.")
        else:
            print(f"All orders finished after {ticks} tick(s). "
                  f"Time now: {self.system.current_time}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Persist settings, riders and orders to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"Could not save to '{path}': {exc}")
        print(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        history = self.inputs.history
        if not history:
            print("No commands recorded yet.")
            return
        for index, line in enumerate(history, start=1):
            print(f"{index:>4}  {line}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False
        print("Goodbye.")


def configure_logging() -> None:
    """Send log output to dispatch.log in the working directory."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list; the first item may be a config path.

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else list(argv)
    configure_logging()
    config_path = args[0] if args else None
    app = DispatchApp(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
