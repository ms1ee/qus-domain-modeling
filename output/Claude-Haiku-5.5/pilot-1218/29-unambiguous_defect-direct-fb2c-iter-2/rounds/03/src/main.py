"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with::

    python src/main.py

Every iteration of the main loop processes one command and then advances
simulated time by one tick (``quit`` and ``tick`` handle time themselves).
"""

import logging
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import COMMAND_HELP, InputError, InputManager
from order import OrderManager
from path_planner import MAP_SIZE
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
MAX_TICK_BATCH = 1000

logger = logging.getLogger("dispatch")

BANNER = (
    "=" * 60 + "\n"
    "  Food Delivery Order Dispatch System (8x8 grid, 0-800 units)\n"
    "  Type 'help' for commands. Each command advances one tick.\n"
    + "=" * 60
)


class Application:
    """Wires the managers together and runs the interactive loop."""

    def __init__(self, input_manager: Optional[InputManager] = None) -> None:
        """Initialise global state, managers and configuration."""
        init_system()
        self.system = SystemManager()
        self.system.load_parameters(CONFIG_FILE)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = input_manager or InputManager()
        self._handlers: Dict[str, Callable[[List[str]], Optional[bool]]] = {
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break

            advance = True
            if line:
                try:
                    advance = self.execute(line)
                except InputError as exc:
                    print(f"Input error: {exc}")
                except RuntimeError as exc:
                    print(f"Cannot complete request: {exc}")
                except Exception as exc:  # error recovery
                    logger.exception("Unexpected error: %s", exc)
                    print("An unexpected error occurred; system state was checked and repaired.")
                    self.system.consistency_check()

            if advance and self.system.running:
                self.system.advance_tick()

        print("Simulation ended.")

    def execute(self, line: str) -> bool:
        """Dispatch one command line.

        Returns:
            True if the command should be followed by one tick of time.
        """
        name, args = self.inputs.parse_command(line)
        result = self._handlers[name](args)
        return result is not False

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create and assign an order from four coordinates."""
        if args:
            tokens = args
        else:
            text = self.inputs.read_line(
                f"Enter restaurant_x restaurant_y customer_x customer_y (0-{MAP_SIZE}): "
            )
            tokens = self.inputs.split_order_text(text)
        coords = self.inputs.parse_coordinates(tokens)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        order, rider, new_added = self.orders.dispatch(restaurant, customer)
        route = rider.planned_points()
        print(self.display.format_dispatch_summary(order, rider, new_added, route))
        print(self.display.render_map(riders=[rider], orders=[order], routes={rider.rider_id: route}))

    def cmd_status(self, args: List[str]) -> None:
        """Print system funds and a snapshot of every rider."""
        print(self.display.format_status(self.system.funds, self.system.tick, self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details of every order."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status change log of every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders, orders and routes."""
        riders = self.system.riders
        routes = {r.rider_id: r.planned_points() for r in riders if r.orders}
        print(self.display.render_map(riders=riders, orders=self.orders.active_orders(), routes=routes))

    def cmd_tick(self, args: List[str]) -> bool:
        """Advance simulated time by ``n`` ticks (default 1)."""
        count = self.inputs.parse_count(args, default=1, maximum=MAX_TICK_BATCH)
        for _ in range(count):
            self.system.advance_tick()
        print(f"Advanced {count} tick(s); simulated time is now {self.system.tick}.")
        return False

    def cmd_save(self, args: List[str]) -> None:
        """Write the system state to a JSON file."""
        path = args[0] if args else STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not write '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List the commands entered in this session."""
        entries = self.inputs.history_entries()
        if not entries:
            print("No commands entered yet.")
            return
        for index, entry in enumerate(entries, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> bool:
        """Show the command list (does not consume simulated time)."""
        print("Commands (shortcuts: s, st, o, r, m, t, h, q):")
        for key in ("start", "status", "orders", "riders", "map", "tick", "save", "history", "help", "quit"):
            print("  " + COMMAND_HELP[key])
        return False

    def cmd_quit(self, args: List[str]) -> bool:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")
        return False


def main() -> int:
    """Configure logging and start the interactive application."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
