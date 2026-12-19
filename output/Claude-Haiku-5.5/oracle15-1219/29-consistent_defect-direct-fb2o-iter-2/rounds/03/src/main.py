"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from rider import Rider
from settings import BASE_DIR, CONFIG, COORD_MAX, COORD_MIN, LOG_LEVEL
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = "Food Delivery Dispatch Simulator - type 'help' for commands."

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant, then customer; 0-800)
  status               Funds, riders and their current orders
  orders               All orders with timing and assignment data
  riders               Status-change log for every rider
  map                  ASCII map with riders and order points
  tick [n]             Advance the simulation by n ticks (default 1)
  save [file]          Save riders and orders to a JSON file
  load [file]          Load riders and orders from a JSON file
  history              Show recent commands
  help                 Show this help
  quit | exit          Leave the program
Shortcuts: n=start s=status o=orders r=riders m=map t=tick h=help q=quit"""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self):
        """Initialise system state and collaborating managers."""
        self.system = init_system()
        self.order_manager = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = self.system.planner
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """Run the read-execute loop until the running flag is cleared."""
        print(BANNER)
        while globalvar.get_value("running", True):
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                globalvar.set_value("running", False)
                break
            if not line:
                continue
            try:
                self.execute(line)
            except InputError as exc:
                print("Input error: %s" % exc)
            except Exception as exc:  # error recovery: keep the program alive
                logger.exception("Command failed: %s", line)
                print("Error: %s. The system state was kept; details are in dispatch.log." % exc)
                self._recover()
        print("Goodbye.")

    def execute(self, line):
        """Parse and run one command line."""
        command, args = self.inputs.parse(line)
        if command is None:
            print("Unknown command. Type 'help' for the list of commands.")
            return
        self.commands[command](args)

    def _recover(self):
        """Rebuild routes for all riders after an unexpected failure."""
        for rider in self.system.riders:
            try:
                rider.restore_route()
            except Exception:  # pragma: no cover - defensive
                logger.exception("Could not recover rider %s", rider.rider_id)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _rider_for(self, order):
        for rider in self.system.riders:
            if rider.rider_id == order.rider_id:
                return rider
        return None

    def _prompt_order_tokens(self):
        line = self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        return line.split()

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args):
        """Create an order, dispatch it and show the route."""
        tokens = args if args else self._prompt_order_tokens()
        coords = self.inputs.parse_coordinates(tokens, COORD_MIN, COORD_MAX)
        riders_before = len(self.system.riders)
        order = self.order_manager.create_order(coords)
        self.order_manager.dispatch_pending()

        new_riders = self.system.riders[riders_before:]
        rider = self._rider_for(order)
        res_x, res_y = order.res_pos
        cus_x, cus_y = order.cus_pos
        print("Order #%d created at tick %d" % (order.id, order.start_time))
        print("  Restaurant grid point: (%d, %d)  cell (col %d, row %d)"
              % (res_x, res_y, *self.planner.cell_of(order.res_pos)))
        print("  Customer grid point:   (%d, %d)  cell (col %d, row %d)"
              % (cus_x, cus_y, *self.planner.cell_of(order.cus_pos)))
        print("  Street distance: %d units" % order.distance)
        if new_riders:
            print("  New rider added: #%s (funds now %d)"
                  % (", #".join(str(r.rider_id) for r in new_riders), self.system.funds))
        else:
            print("  No new rider added (funds %d)" % self.system.funds)

        if rider is None:
            print("  No rider available; order #%d stays pending until a rider is free."
                  % order.id)
            return

        to_restaurant = self.planner.plan_route(rider.position, order.res_pos)
        to_customer = self.planner.plan_route(order.res_pos, order.cus_pos)
        waypoints = to_restaurant + to_customer
        length = self.planner.route_length(rider.position, waypoints)
        eta = self.display.render_eta(length, rider.speed)
        print("  Assigned rider: #%d at (%d, %d), state: %s, active orders: %d"
              % (rider.rider_id, rider.x, rider.y, rider.state_name,
                 rider.active_order_count()))
        print("  Rider speed: %d units/tick" % rider.speed)
        print("  Estimated delivery time: %s tick(s)" % eta)
        if rider.active_order_count() > 1:
            print("  (Rider has other active orders; estimate excludes their queue.)")
        print("Route map (R rider, S restaurant, C customer, * route):")
        print(self.display.render_map([rider], [order], route=(rider.position, waypoints)))

    def cmd_status(self, args):
        """Show funds, riders and their order lists."""
        print(self.display.render_status(self.system.funds, self.system.time,
                                         self.system.riders,
                                         self.system.check_consistency()))

    def cmd_orders(self, args):
        """Show the table of all orders."""
        print(self.display.render_orders(self.order_manager.get_orders()))

    def cmd_riders(self, args):
        """Show the status-change log of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and order points."""
        print(self.display.render_map(self.system.riders, self.order_manager.get_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_int(args[0], "tick count", 1, 10000) if args else 1
        for _ in range(count):
            self.order_manager.dispatch_pending()
            self.system.tick()
        busy = sum(1 for r in self.system.riders if r.state != Rider.IDLE)
        print("Advanced %d tick(s); time is now %d. Busy riders: %d/%d."
              % (count, self.system.time, busy, len(self.system.riders)))

    def cmd_save(self, args):
        """Save the state to a JSON file."""
        path = args[0] if args else os.path.join(BASE_DIR, "state.json")
        self.system.save_state(path)
        print("State saved to %s" % path)

    def cmd_load(self, args):
        """Load state from a JSON file, keeping the current state on failure."""
        path = args[0] if args else os.path.join(BASE_DIR, "state.json")
        try:
            self.system.load_state(path)
        except ValueError as exc:
            print("Load failed: %s" % exc)
            return
        print("State loaded from %s (time %d, %d riders, %d orders)"
              % (path, self.system.time, len(self.system.riders), len(self.system.orders)))

    def cmd_history(self, args):
        """Show the most recent commands."""
        entries = self.inputs.history[-20:]
        if not entries:
            print("No history yet.")
            return
        start = len(self.inputs.history) - len(entries) + 1
        for index, entry in enumerate(entries, start=start):
            print("  %3d  %s" % (index, entry))

    def cmd_help(self, args):
        """Show the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Leave the program."""
        self.system.stop()


def setup_logging():
    """Configure file logging for the dispatch system."""
    level_name = str(LOG_LEVEL).upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        filename=os.path.join(BASE_DIR, "dispatch.log"),
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
    """Program entry point. Returns the process exit code."""
    setup_logging()
    logger.info("Starting dispatch simulator with config %s", CONFIG)
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
