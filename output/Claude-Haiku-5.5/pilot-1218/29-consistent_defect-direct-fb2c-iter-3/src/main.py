"""Command-line entry point for the Food Delivery Order Dispatch System."""

import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager, init_system, load_config  # noqa: E402

logger = logging.getLogger("dispatch")

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  [n]  Create an order (restaurant then customer, 0-1000)
  status               [s]  Funds, riders, positions, and order lists
  orders               [o]  All orders with time, distance, and rider
  riders               [r]  Full status-change log for every rider
  map                  [m]  ASCII map with riders and active orders
  tick [n]             [t]  Advance simulated time by n ticks (default 1)
  save                 [sv] Save the system snapshot to the state file
  history              [hist] Show command history
  !! / !n                   Re-run the last command or history entry n
  help                 [h]  Show this help
  quit / exit          [q]/[x] Save and exit
"""


def configure_logging(config):
    """Send debug and error logs to the configured log file."""
    try:
        logging.basicConfig(
            filename=config.get("log_file", "dispatch.log"),
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class DispatchApp:
    """Interactive application wiring together all system modules."""

    def __init__(self):
        """Initialize the system and its collaborators."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inp = InputManager()

    def run(self):
        """Run the main command loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                raw = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self._autosave()
                self.system.stop()
                break
            if not raw:
                continue
            try:
                line = self.inp.expand_history(raw)
                self.inp.record(line)
                self.execute(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # broad: keep the simulator alive
                logger.exception("Command failed: %s", raw)
                print(f"Error: {exc}. Attempting state recovery...")
                for issue in self.system.repair_state():
                    print(f"  - {issue}")
        print("Goodbye.")

    def execute(self, line):
        """Parse and dispatch a single command line."""
        command, args = self.inp.parse(line)
        handler = getattr(self, f"cmd_{command}")
        handler(args)

    def cmd_start(self, args):
        """Create an order, assign a rider, and show the route."""
        if not args:
            args = self.inp.read_line(
                "  enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        rx, ry, cx, cy = self.inp.parse_coordinates(args)
        riders_before = len(self.system.riders)
        order = self.orders.create_order(rx, ry, cx, cy)
        print(f"Order #{order.id} created at tick {order.created_tick}.")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")

        assignments = self.orders.dispatch_pending()
        match = next((item for item in assignments if item[0] is order), None)
        if match is None:
            print("No rider could be assigned; the order remains pending.")
            print(f"  System funds: {self.system.funds}")
            return
        _, rider, new_rider = match
        added = new_rider or len(self.system.riders) > riders_before
        print(f"  New rider added: {'yes' if added else 'no'}")
        print(f"  Assigned rider: #{rider.rider_id} at {rider.position}, speed {rider.speed} units/tick")

        waypoints = self.planner.plan_multi(rider.position, [order.res_pos, order.cus_pos])
        length = self.planner.path_length(rider.position, waypoints)
        eta = math.ceil(length / rider.speed) if length else 0
        print(f"  Route length: {length} units, estimated time: {eta} tick(s)")
        route_points = [rider.position] + waypoints
        print(self.display.render_map(self.system.riders, [order], route=route_points))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        self.system.repair_state()
        print(self.display.render_status(
            int(self._tick()),
            self.system.funds,
            self.system.riders,
            len(self.orders.pending_orders()),
        ))

    def cmd_orders(self, args):
        """Print the table of all orders."""
        from globalvar import get_value
        print(self.display.render_orders(get_value("orders", [])))

    def cmd_riders(self, args):
        """Print every recorded rider status change."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        from globalvar import get_value
        print(self.display.render_map(self.system.riders, get_value("orders", [])))

    def cmd_tick(self, args):
        """Advance simulated time."""
        count = self.inp.parse_tick_count(args)
        self.orders.dispatch_pending()
        delivered = self.system.advance(count)
        print(f"Advanced {count} tick(s). Current tick: {self._tick()}. "
              f"Deliveries completed: {delivered}.")

    def cmd_save(self, args):
        """Save the system snapshot to the state file."""
        path = self.system.config.get("state_file", "dispatch_state.json")
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Print command history."""
        lines = self.inp.history_lines()
        print("\n".join(lines) if lines else "No history yet.")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Save the state and stop the program."""
        self._autosave()
        self.system.stop()

    def cmd_exit(self, args):
        """Alias of quit."""
        self.cmd_quit(args)

    def _tick(self):
        """Return the current simulated tick."""
        from globalvar import get_value
        return get_value("tick", 0)

    def _autosave(self):
        """Save state quietly, logging any failure."""
        path = self.system.config.get("state_file", "dispatch_state.json")
        try:
            self.system.save_state(path)
        except OSError as exc:
            logger.error("Could not save state to %s: %s", path, exc)
            print(f"Warning: could not save state ({exc}).")


def main():
    """Program entry point."""
    config = load_config()
    configure_logging(config)
    app = DispatchApp()
    app.run()


if __name__ == "__main__":
    main()
