"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py
"""

import logging
import math
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import system
from display import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from order import OrderManager
from order_model import to_cell_center
from path_planner import PathPlanner
from system import SystemManager

LOG_FILE = "dispatch.log"
CONFIG_FILE = "config.json"
STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

logger = logging.getLogger("dispatch")


def setup_logging() -> None:
    """Configure file logging. Failure to create the log file is tolerated."""
    try:
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError as exc:
        sys.stderr.write(f"Warning: logging disabled ({exc})\n")


class DispatchApp:
    """Interactive command loop that wires the system modules together.

    Attributes:
        system: Global system manager.
        orders: Order manager.
        display: Output formatter.
        inputs: Input parser and history.
    """

    def __init__(self, inputs: Optional[InputManager] = None,
                 display: Optional[DisplayManager] = None,
                 out: Callable[[str], None] = print) -> None:
        """Initialise the system, load optional configuration and recruit.

        Args:
            inputs: Input manager (created if omitted).
            display: Display manager (created if omitted).
            out: Output function.
        """
        system.init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = display or DisplayManager()
        self.inputs = inputs or InputManager(writer=out)
        self._out = out
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "map": self.cmd_map,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "quit": self.cmd_quit,
        }
        self._load_default_config()
        added = self.system.recruit_if_needed()
        for rider in added:
            logger.info("startup recruited rider %s", rider.rider_id)

    def _load_default_config(self) -> None:
        """Load ``config.json`` from the working directory if it exists."""
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            self.system.load_config(CONFIG_FILE)
        except (OSError, ValueError) as exc:
            logger.error("failed to load %s: %s", CONFIG_FILE, exc)
            self._out(f"Warning: could not load {CONFIG_FILE}: {exc}. Using defaults.")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self._out("Food Delivery Dispatch System. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                self._out("\nExiting.")
                break
            except InputError as exc:
                self._out(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                command, args = self.inputs.parse_command(line)
                self._handlers[command](args)
            except InputError as exc:
                self._out(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.exception("command '%s' failed", line)
                self._out(f"Unexpected error: {exc}. Attempting state recovery.")
                self.system.check_consistency()

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order from user-entered coordinates and assign a rider.

        Prints the grid positions of restaurant and customer, whether a new
        rider was recruited, the assigned rider and a route map.

        Args:
            args: Unused; coordinates are requested interactively.
        """
        coords = self.inputs.read_order_coordinates()
        if coords is None:
            self._out("Order input cancelled.")
            return
        rx, ry, cx, cy = coords
        restaurant_cell = to_cell_center(rx, ry)
        customer_cell = to_cell_center(cx, cy)

        self.system.add_funds(self.system.config("delivery_fee"))
        new_riders = self.system.recruit_if_needed()
        order = self.orders.create_order((rx, ry), (cx, cy))
        rider = self.orders.assign_order(order)

        self._out(f"Order #{order.id} created at tick {order.start_tick}.")
        self._out(f"Restaurant grid position: {restaurant_cell} | "
                  f"Customer grid position: {customer_cell}")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self._out(f"New rider added: yes ({ids})")
        else:
            self._out("New rider added: no")

        if rider is None:
            self._out("No rider available. The order is pending and will be "
                      "assigned on the next tick.")
            return

        to_restaurant = PathPlanner.plan(rider.position, restaurant_cell)
        to_customer = PathPlanner.plan(restaurant_cell, customer_cell)
        route = [rider.position] + to_restaurant + to_customer
        length = PathPlanner.route_length(rider.position, to_restaurant + to_customer)
        est_ticks = PathPlanner.estimate_ticks(length, rider.speed)
        queued_ahead = len(rider.orders) - 1

        self._out(f"Assigned to Rider #{rider.rider_id} | speed: {rider.speed} units/tick | "
                  f"route length: {length} | estimated time: {est_ticks} tick(s) | "
                  f"orders ahead in queue: {queued_ahead}")
        self._out(self.display.render_map(routes=[route]))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot.

        Args:
            args: Unused.
        """
        stats = self.orders.statistics()
        self._out(self.display.render_status(
            tick=self.system.current_tick(),
            funds=self.system.funds,
            riders=self.system.get_riders(),
            pending_count=stats["pending"],
            completed_count=stats["completed"],
        ))
        self._out(f"Average delivery time: {stats['avg_time']} tick(s) | "
                  f"average efficiency: {stats['avg_efficiency']} units/tick")

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders.

        Args:
            args: Unused.
        """
        self._out(self.display.render_orders(self.orders.get_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status change log.

        Args:
            args: Unused.
        """
        self._out(self.display.render_rider_log(self.system.get_riders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.

        Raises:
            InputError: If the tick count is invalid.
        """
        count = 1
        if args:
            count = self.inputs.parse_int(args[0], "tick count", 1, MAX_TICKS_PER_COMMAND)
        tick = self.system.current_tick()
        for _ in range(count):
            tick = self.system.advance_tick()
            self.orders.assign_pending()
        issues = self.system.check_consistency()
        completed = len(self.orders.completed_orders())
        self._out(f"Advanced {count} tick(s). Current tick: {tick}. "
                  f"Completed orders: {completed}.")
        for issue in issues:
            self._out(f"Recovered: {issue}")

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map of riders and orders.

        Args:
            args: Unused.
        """
        self._out(self.display.render_map())

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history.

        Args:
            args: Unused.
        """
        if not self.inputs.history:
            self._out("No commands in history.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self._out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help.

        Args:
            args: Unused.
        """
        self._out(HELP_TEXT)

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._out(f"Could not save to {path}: {exc}")
            return
        self._out(f"State saved to {path}.")

    def cmd_load(self, args: List[str]) -> None:
        """Load system parameters from a JSON configuration file.

        Args:
            args: Optional configuration path.
        """
        path = args[0] if args else CONFIG_FILE
        if not os.path.exists(path):
            self._out(f"Configuration file not found: {path}")
            return
        try:
            self.system.load_config(path)
        except (OSError, ValueError) as exc:
            self._out(f"Could not load {path}: {exc}")
            return
        self._out(f"Configuration loaded from {path}.")

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop.

        Args:
            args: Unused.
        """
        self.system.stop()
        self._out("Goodbye!")


def main() -> int:
    """Start the interactive dispatch simulator.

    Returns:
        Process exit code.
    """
    setup_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
