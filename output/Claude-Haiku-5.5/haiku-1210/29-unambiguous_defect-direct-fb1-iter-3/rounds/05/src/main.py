"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config path/to/config.json] [--debug]``.
"""

import argparse
import logging
import math
import sys

import globalvar  # noqa: F401  (ensures the global store module is loaded)
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from system import init_system, load_config_file, SystemManager

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coords (0-800)
  status               (st) System funds, riders and their states
  orders               (o)  All orders with time, distance and rider
  riders               (r)  Full status-change log of every rider
  map                  (m)  ASCII map of riders and active orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [file]               Save state as JSON (default dispatch_state.json)
  history                   Show previously entered commands
  help                 (h)  Show this help
  quit                 (q)  Exit (also: exit)
"""


class App:
    """Interactive application wiring managers together."""

    def __init__(self, config=None):
        """Create the application.

        Args:
            config: Optional configuration dictionary.
        """
        self.system = init_system(config)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager()

    # ----- main loop ---------------------------------------------------
    def run(self):
        """Run the read-dispatch loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.dispatch(line)
            except Exception as exc:  # error recovery: keep the system alive
                logger.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. System state preserved.")
        print("Goodbye.")
        return 0

    def dispatch(self, line):
        """Parse one command line and call the matching handler."""
        parts = line.split()
        command = self.inp.resolve_command(parts[0])
        if command is None:
            print(f"Unknown command '{parts[0]}'. Type 'help' for the list.")
            return
        handler = getattr(self, f"cmd_{command}")
        handler(parts[1:])

    # ----- commands ----------------------------------------------------
    def cmd_help(self, args):
        """Show the command list."""
        print(HELP_TEXT)

    def cmd_history(self, args):
        """Show entered commands."""
        if not self.inp.history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_start(self, args):
        """Create an order, assign a rider and show the route."""
        coords = self.inp.prompt_coordinates(args or None)
        if coords is None:
            print("Order input cancelled.")
            return
        res_raw = (coords[0], coords[1])
        cus_raw = (coords[2], coords[3])
        order = self.orders.create_order(res_raw, cus_raw)
        rider, is_new = self.orders.assign_order(order)
        if rider is None:
            print(f"Order {order.id} is pending: no rider is available and "
                  f"funds ({self.system.get_funds()}) are below the recruit cost "
                  f"({self.system.config['recruit_cost']}).")
            return

        to_restaurant = PathPlanner.plan_path(rider.position, order.res_pos)
        to_customer = PathPlanner.plan_path(order.res_pos, order.cus_pos)
        route = to_restaurant + to_customer[1:]
        length = PathPlanner.path_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0

        print(f"Order {order.id} created at tick {order.start_tick}.")
        print(f"Restaurant grid point: {order.res_pos}")
        print(f"Customer grid point:   {order.cus_pos}")
        if is_new:
            print(f"New rider recruited: rider {rider.rider_id} "
                  f"(cost {self.system.config['recruit_cost']}, "
                  f"funds now {self.system.get_funds()}).")
        else:
            print(f"Assigned to existing rider {rider.rider_id}.")
        print(f"Rider speed: {rider.speed} units/tick | route length: {length} "
              f"units | estimated time: {eta} tick(s) (if started now)")
        print(self.display.render_route(route, rider, order))

    def cmd_status(self, args):
        """Show funds, riders and consistency warnings."""
        warnings = self.system.check_consistency()
        print(self.display.render_status(
            self.system.get_funds(), self.system.get_riders(),
            self._tick(), warnings))

    def cmd_orders(self, args):
        """Show the order table."""
        print(self.display.render_orders(get_orders()))

    def cmd_riders(self, args):
        """Show the rider status-change log."""
        print(self.display.render_rider_logs(self.system.get_riders()))

    def cmd_map(self, args):
        """Show the ASCII map."""
        print(self.display.render_map(self.system.get_riders(),
                                      self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        try:
            count = self.inp.parse_int_argument(args, 1, 1, MAX_TICKS_PER_COMMAND)
        except ValueError as exc:
            print(f"Invalid tick count: {exc}.")
            return
        completed_before = len(self.orders.completed_orders())
        for _ in range(count):
            self.system.step()
        delivered = len(self.orders.completed_orders()) - completed_before
        print(f"Advanced {count} tick(s). Current tick: {self._tick()}. "
              f"Deliveries completed: {delivered}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}.")

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()

    def _tick(self):
        """Return the current simulation tick."""
        return globalvar.get_value("tick") or 0


def get_orders():
    """Return the global order history list."""
    return globalvar.get_value("orders") or []


def build_arg_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    return parser


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config = None
    if args.config:
        try:
            config = load_config_file(args.config)
        except (OSError, ValueError) as exc:
            print(f"Could not load configuration ({exc}); using defaults.")
            config = None
    app = App(config)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
