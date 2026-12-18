"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Each iteration of the main loop represents
one unit of simulated time (a tick): the command is executed, the simulation
advances one tick, and pending orders are re-dispatched.
"""

from __future__ import annotations

import logging
import math
import sys
from typing import Callable

from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager, init_system

CONFIG_FILE = "config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_EXTRA_TICKS = 10000

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Wires together the managers and runs the interactive loop."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output: Callable[..., None] = print,
    ) -> None:
        """Create the application and initialise the system state.

        Args:
            input_func: Function used to read user input.
            output: Function used to print output.
        """
        init_system()
        self.system = SystemManager()
        self.system.load_config(CONFIG_FILE)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._input = input_func
        self._print = output
        self._commands: dict[str, Callable[[list[str]], None]] = {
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
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> int:
        """Run the interactive loop until the user quits.

        Returns:
            Process exit code (0 on normal exit).
        """
        self._print("Food Delivery Dispatch Simulator (type 'help' for commands)")
        while self.system.is_running:
            try:
                raw = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self.system.shutdown()
                break
            self._execute(raw)
            if self.system.is_running:
                self._tick()
        self._print("Goodbye.")
        return 0

    def _execute(self, raw: str) -> None:
        """Resolve, parse and run one command with error recovery."""
        try:
            line = self.inputs.resolve(raw)
            if not line:
                return
            self.inputs.record(line)
            name, args = self.inputs.parse(line)
            self._commands[name](args)
        except ValueError as exc:
            self._print(f"Error: {exc}")
        except Exception as exc:  # pragma: no cover - defensive recovery
            logger.exception("Unexpected failure: %s", exc)
            self._print("Unexpected internal error; attempting state recovery.")
            issues = self.system.check_consistency(repair=True)
            for issue in issues:
                self._print(f"  recovered: {issue}")

    def _tick(self) -> None:
        """Advance simulated time by one tick and dispatch waiting orders."""
        self.system.tick()
        self.orders.dispatch_pending()

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: list[str]) -> None:
        """Place a new order and report its assignment and route."""
        restaurant, customer = self.inputs.read_order_coordinates(
            args, self._input
        )
        riders_before = len(self.system.riders)
        order = self.orders.create_order(restaurant, customer)
        assignments = self.orders.dispatch_pending()
        rider_added = len(self.system.riders) > riders_before

        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(
            f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})"
        )
        self._print(
            f"Customer grid point:   ({order.customer_x}, {order.customer_y})"
        )
        self._print(f"New rider added: {'yes' if rider_added else 'no'}")

        rider: Rider | None = None
        for assigned_order, assigned_rider in assignments:
            if assigned_order is order:
                rider = assigned_rider
                break
        if rider is None:
            self._print("No rider available yet; the order stays pending.")
            return

        self._print(
            f"Assigned to rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick)."
        )
        route = self._route_points(rider, order)
        total = PathPlanner.route_length(rider.position, route[1:])
        ticks = math.ceil(total / rider.speed) if rider.speed else 0
        self._print(
            f"Planned route: {total} units, about {ticks} ticks "
            "(ignores orders already queued on this rider)."
        )
        self._print(
            self.display.render_map(
                self.system.riders, self.orders.active_orders(), route
            )
        )

    def _route_points(self, rider: Rider, order) -> list[tuple[int, int]]:
        """Return the rider -> restaurant -> customer polyline."""
        start = rider.position
        points = [start]
        to_restaurant = self.planner.plan_route(start, order.restaurant_pos)
        points.extend(to_restaurant)
        last = points[-1]
        points.extend(self.planner.plan_route(last, order.customer_pos))
        return points

    def cmd_status(self, args: list[str]) -> None:
        """Show system funds, riders and their order lists."""
        self._print(
            self.display.render_status(self.system.funds, self.system.riders)
        )
        issues = self.system.check_consistency()
        if issues:
            self._print("Consistency: " + "; ".join(issues))
        else:
            self._print("Consistency: OK")

    def cmd_orders(self, args: list[str]) -> None:
        """Show details for all orders."""
        self._print(self.display.render_orders(OrderManager.all_orders()))

    def cmd_riders(self, args: list[str]) -> None:
        """Show every recorded rider status change."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: list[str]) -> None:
        """Show the ASCII map of riders and active orders."""
        self._print(
            self.display.render_map(
                self.system.riders, self.orders.active_orders()
            )
        )

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by an additional ``n`` ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.") from None
        if not 0 <= count <= MAX_EXTRA_TICKS:
            raise ValueError(f"Tick count must be 0-{MAX_EXTRA_TICKS}.")
        for _ in range(count):
            self._tick()
        self._print(f"Simulation time is now tick {self.system.current_tick}.")

    def cmd_save(self, args: list[str]) -> None:
        """Save the system state as JSON."""
        path = args[0] if args else DEFAULT_STATE_FILE
        if self.system.save_state(path):
            self._print(f"State saved to {path}.")
        else:
            self._print(f"Error: could not write {path}.")

    def cmd_history(self, args: list[str]) -> None:
        """List previously executed commands."""
        if not self.inputs.command_history:
            self._print("History is empty.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            self._print(f"  {index:>3}  {line}")

    def cmd_help(self, args: list[str]) -> None:
        """Print the command reference."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (``--debug`` enables verbose logging).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in args else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
