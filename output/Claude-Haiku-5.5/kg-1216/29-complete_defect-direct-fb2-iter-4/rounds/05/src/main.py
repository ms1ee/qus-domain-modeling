"""Entry point and interactive command loop for the dispatch simulator.

Run with: ``python src/main.py [--config config.json] [--debug]``
"""

import argparse
import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from globalvar import get_value  # noqa: E402
from input_manager import HELP_TEXT, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from order_model import cell_center, grid_index  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

BANNER = """==============================================
 Food Delivery Order Dispatch Simulator
 Map: 800x800 units, 8x8 grid of 100-unit cells
 Type 'help' for commands.
=============================================="""


class App:
    """Interactive application that wires the managers together.

    Attributes:
        system: SystemManager holding funds, riders and the clock.
        order_manager: OrderManager for order lifecycle operations.
        display: DisplayManager for text output.
        inputs: InputManager for reading and parsing commands.
    """

    def __init__(self) -> None:
        """Create the managers and the command dispatch table."""
        self.system = SystemManager()
        self.order_manager = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until quit, EOF or interrupt."""
        print(BANNER)
        while self.system.is_running():
            try:
                line = self.inputs.read_line("dispatch> ")
            except ValueError as exc:
                print(f"Input error: {exc}")
                continue
            except KeyboardInterrupt:
                print()
                break
            if line is None:
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:  # keep the simulator alive on unexpected errors
                logger.exception("Unexpected error while executing %r", line)
                print("An unexpected error occurred. Checking system state...")
            self._check_state()
        self.shutdown()

    def execute(self, line: str) -> None:
        """Parse one command line and call its handler."""
        command, args = InputManager.parse_command(line)
        if not command:
            return
        self.handlers[command](args)

    def _check_state(self) -> None:
        """Verify global consistency and repair any problems found."""
        issues = self.system.check_consistency()
        if issues:
            logger.warning("Consistency issues: %s", "; ".join(issues))
            repairs = self.system.recover()
            print("System state repaired: " + "; ".join(repairs or ["issues cleared"]))

    def shutdown(self) -> None:
        """Save the state file and report where it was written."""
        path = self.system.save_state()
        if path:
            print(f"State saved to {path}")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args) -> None:
        """Create an order from four coordinates and run it to completion."""
        if args:
            tokens = args
        else:
            print("Enter: restaurant x y, customer x y (integers 0-800). Example: 120 340 600 80")
            line = self.inputs.read_line("start> ")
            if line is None:
                raise ValueError("No coordinates entered.")
            tokens = line.split()
        coords = InputManager.parse_coordinates(tokens)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        order, recruited = self.order_manager.create_order(restaurant, customer)
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        print(f"Order #{order.id} created at tick {order.created_tick}")
        print(f"  Restaurant input {restaurant} -> grid cell "
              f"({grid_index(restaurant[0])}, {grid_index(restaurant[1])}), center ({rx}, {ry})")
        print(f"  Customer input   {customer} -> grid cell "
              f"({grid_index(customer[0])}, {grid_index(customer[1])}), center ({cx}, {cy})")
        if recruited:
            newest = self.system.riders[-1]
            print(f"  New rider added: rider #{newest.rider_id}")
        else:
            print("  No new rider added")

        if order.rider_id is None:
            print(f"  No rider is available yet (funds {self.system.funds}, "
                  f"recruit threshold {self.system.snapshot()['recruit_threshold']}). "
                  "Order is queued.")
            return

        rider = self.system.get_rider(order.rider_id)
        print(f"  Assigned to rider #{order.rider_id} (speed {rider.speed} units/tick)")
        completed = self.order_manager.run_until_complete(order)
        speed = rider.speed if rider is not None else 1
        print(self.display.render_route(order, speed))
        if completed:
            print(f"Order #{order.id} delivered: time {order.time_taken} ticks, "
                  f"distance {order.distance} units, efficiency {order.efficiency} units/tick")
        else:
            print(f"Order #{order.id} is not completed yet (no free rider within the tick limit).")

    def cmd_status(self, args) -> None:
        """Show funds, rider count, rider states and order lists."""
        print(self.display.render_status(self.system.snapshot()))

    def cmd_orders(self, args) -> None:
        """Show details of all orders."""
        print(self.display.render_orders(self.order_manager.get_all_orders()))

    def cmd_riders(self, args) -> None:
        """Show every recorded rider status change."""
        print(self.display.render_riders(self.system.riders))

    def cmd_map(self, args) -> None:
        """Show the ASCII map with riders and orders."""
        print(self.display.render_map(self.system.riders, self.order_manager.get_all_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = InputManager.parse_integer(args[0], "tick count")
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
            self.order_manager.assign_pending()
        print(f"Advanced {count} tick(s); current tick {get_value('tick', 0)}.")

    def cmd_history(self, args) -> None:
        """Show the most recent commands."""
        entries = self.inputs.get_history(20)
        if not entries:
            print("No command history yet.")
            return
        for index, entry in enumerate(entries, 1):
            print(f"  {index:>3}. {entry}")

    def cmd_help(self, args) -> None:
        """Show the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def main(argv=None) -> int:
    """Parse command-line options, initialise the system and run the app."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    init_system(options.config)
    App().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
