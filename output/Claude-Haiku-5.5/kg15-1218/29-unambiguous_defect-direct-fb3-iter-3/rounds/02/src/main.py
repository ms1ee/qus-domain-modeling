"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--config CONFIG_JSON] [--debug]
"""

import argparse
import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system, load_config_file

logger = logging.getLogger("dispatch")

BANNER = """\
==========================================================
 Food Delivery Order Dispatch System (8x8 grid, 800x800)
 Type 'help' for commands. Each 'tick' advances simulated time.
=========================================================="""

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order and assign a rider. Prompts if no args.
  status               (st) Funds, riders (location, state, orders) and active orders.
  orders               (o)  Details of all orders.
  riders               (r)  Full status-change log for all riders.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance simulated time by n ticks (default 1).
  save [path]          Save a JSON snapshot (default data/state.json).
  history              (h)  Show command history.
  !! / !n                   Repeat the last command / history entry n.
  help                 (?)  Show this help.
  quit | exit          (q)  Exit the program.
Coordinates are integers in 0-800."""


class DispatchApp:
    """Interactive application loop binding commands to system operations."""

    def __init__(self, system):
        """Create the application.

        Args:
            system: The SystemManager controlling funds and riders.
        """
        self.system = system
        self.orders = OrderManager(system)
        self.display = DisplayManager()
        self.inputs = InputManager()

    def _handlers(self):
        return {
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

    def run(self):
        """Run the main command loop until quit or end of input."""
        print(BANNER)
        handlers = self._handlers()
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                command, args, expanded = self.inputs.resolve(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            self.inputs.record(expanded)
            try:
                handlers[command](args)
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the system alive
                logger.exception("Command '%s' failed", command)
                print("Error: unexpected failure; system state has been preserved.")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order from four coordinates and assign a rider."""
        if args:
            tokens = args
        else:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = input(prompt).split()
        coords = self.inputs.parse_coordinates(tokens)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        order = self.orders.create_order(restaurant, customer)
        try:
            rider, new_rider = self.orders.assign_order(order)
        except RuntimeError as exc:
            self.orders.cancel_order(order)
            print(f"Error: order not accepted: {exc}")
            return

        route = PathPlanner.route_points(rider.position, order.restaurant, order.customer)
        length = PathPlanner.path_length(route[0], route[1:])
        eta = self.display.estimate_ticks(length, rider.speed)
        print(self.display.format_assignment(order, rider, new_rider, route, length, eta))
        print(self.display.render_map(self.system.riders, self.orders.active_orders(), route))

    def cmd_status(self, _args):
        """Print the system snapshot."""
        print(self.display.format_status(self.system.funds, self.system.riders,
                                         globalvar.get_value("orders", [])))

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.format_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, _args):
        """Print every recorded rider status change."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, _args):
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation clock."""
        steps = self.inputs.parse_steps(args)
        changes = 0
        for _ in range(steps):
            changes += self.system.tick()
        completed = sum(1 for o in globalvar.get_value("orders", []) if o.status == "completed")
        print(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}. "
              f"Rider state changes: {changes}. Completed orders: {completed}. "
              f"Funds: {self.system.funds}.")

    def cmd_save(self, args):
        """Save a JSON snapshot of the system."""
        path = args[0] if args else config.DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Error: could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, _args):
        """Print the command history."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        globalvar.set_value("system_running", False)


def build_parser():
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding system parameters")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if args.config:
        try:
            load_config_file(args.config)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration '{args.config}': {exc}")

    init_system()
    system = SystemManager()
    DispatchApp(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
