"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Usage:
    python src/main.py [--config path/to/config.json] [--debug]
"""

import logging
import math
import sys

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = ("Food Delivery Order Dispatch System\n"
          "Map: 800x800 units, 8x8 grid of 100-unit cells. "
          "Type 'help' for commands.")


class Application:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path=None):
        """Initialise the system and all managers.

        Args:
            config_path: Optional JSON configuration file path.
        """
        self.system = init_system(config_path)
        self.orders = OrderManager(self.system)
        self.inputs = InputManager()
        self.display = DisplayManager(PathPlanner())
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "help": self.cmd_help,
            "history": self.cmd_history,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until the system is stopped."""
        print(BANNER)
        while self.system.is_running():
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            try:
                self.execute(raw)
            except InputError as exc:
                print("Error: %s" % exc)
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Unexpected failure executing %r", raw)
                print("Internal error (recovered): %s" % exc)
                repaired = self.system.check_consistency()
                if repaired:
                    print("Repaired %d rider state(s)." % repaired)

    def execute(self, raw):
        """Expand, record, parse and dispatch one command line.

        Args:
            raw: Raw user input.
        """
        expanded = self.inputs.expand(raw)
        self.inputs.remember(expanded)
        name, args = self.inputs.parse_command(expanded)
        self.handlers[name](args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order from four coordinates and show the assignment."""
        if not args:
            args = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.inputs.parse_coordinates(args)
        result = self.orders.submit_order(coords[:2], coords[2:])
        order = result["order"]
        res_x, res_y = result["res_grid"]
        cus_x, cus_y = result["cus_grid"]

        print("Order #%d created." % order.id)
        print("  Restaurant grid point: (%d, %d)" % (res_x, res_y))
        print("  Customer grid point:   (%d, %d)" % (cus_x, cus_y))
        new_rider = result["new_rider"]
        if new_rider is not None:
            print("  New rider #%d recruited (cost %d). Funds: %d"
                  % (new_rider.rider_id, self.system.recruit_cost,
                     self.system.funds))
        else:
            print("  No new rider recruited. Funds: %d" % self.system.funds)

        rider = result["rider"]
        if rider is None:
            print("  No rider available yet; the order stays pending and will "
                  "be dispatched on the next tick.")
            return

        points, distance = self.orders.estimate_route(rider, order)
        ticks = math.ceil(distance / rider.speed) if rider.speed else 0
        print("  Assigned to rider #%d (speed %d units/tick)."
              % (rider.rider_id, rider.speed))
        print("  Route distance: %d units, estimated time: %d tick(s)."
              % (distance, ticks))
        print(self.display.render_map(riders=[rider], orders=[order],
                                      route=points))

    def cmd_status(self, args):
        """Print the system snapshot."""
        print(self.display.render_status(self.system.funds, self.system.riders))

    def cmd_orders(self, args):
        """Print details for all orders."""
        print(self.display.render_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args):
        """Print the status-change history of all riders."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [order for order in globalvar.get_value("orders", [])
                  if not order.is_completed]
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args):
        """Advance simulated time and dispatch any pending orders."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError("Tick count must be an integer.")
            if not 1 <= steps <= 1000:
                raise InputError("Tick count must be between 1 and 1000.")
        for _ in range(steps):
            self.system.advance_tick()
            self.orders.dispatch_pending()
        all_orders = globalvar.get_value("orders", [])
        completed = sum(1 for order in all_orders if order.is_completed)
        print("Advanced %d tick(s). Current tick: %d. Completed orders: %d/%d. "
              "Pending: %d." % (steps, self.system.tick, completed,
                                len(all_orders), len(self.orders.pending)))

    def cmd_help(self, args):
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_history(self, args):
        """Print the remembered commands."""
        history = self.inputs.history
        if not history:
            print("No command history.")
            return
        for index, line in enumerate(history, start=1):
            print("  %3d  %s" % (index, line))

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = None
    debug = False
    index = 0
    while index < len(args):
        token = args[index]
        if token == "--config" and index + 1 < len(args):
            config_path = args[index + 1]
            index += 2
            continue
        if token == "--debug":
            debug = True
        index += 1

    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = Application(config_path)
    except ValueError as exc:
        print("Configuration error: %s" % exc)
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
