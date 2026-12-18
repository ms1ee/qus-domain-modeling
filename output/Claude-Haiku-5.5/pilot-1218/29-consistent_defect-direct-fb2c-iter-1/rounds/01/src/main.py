"""Command-line entry point for the Food Delivery Order Dispatch System.

Run from the project root with:  python src/main.py
"""
import logging
import math
import sys

import globalvar
from display_manager import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

CONFIG_PATH = "config.json"
STATE_PATH = "dispatch_state.json"
LOG_PATH = "dispatch.log"
MAX_TICK_BATCH = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order (restaurant then customer, 0-1000).
  status               [st] Funds, riders and their current status.
  orders               [o]  All orders with time, distance and rider.
  riders               [r]  Rider status-change history.
  map                  [m]  ASCII map of riders, restaurants and customers.
  tick [n]             [t]  Advance the simulation by n ticks (default 1).
  save [path]          [sv] Save system state to JSON.
  history              [hi] Show command history (use !n to repeat entry n).
  help                 [h]  Show this help.
  quit / exit          [q]  Leave the program."""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self):
        """Initialise the system, managers and command table."""
        self.system = init_system(CONFIG_PATH)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.handlers = {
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
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the read-evaluate loop until the running flag is cleared."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line()
                line = self.inputs.expand_history(line)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                self.dispatch(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # Error recovery: keep the loop alive.
                logging.exception("Unexpected error handling '%s'", line)
                print(f"Unexpected error: {exc}. Attempting recovery...")
                for fix in self.system.check_consistency():
                    print(f"  recovery: {fix}")
        globalvar.set_value("running", False)

    def dispatch(self, line):
        """Parse one command line and call its handler.

        Args:
            line: Raw command line.
        """
        command, args = self.inputs.parse_command(line)
        if not command:
            return
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the list.")
            return
        handler(args)

    def _prompt_coordinates(self):
        """Prompt for four coordinates when none were given on the command line."""
        raw = self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        return raw.split()

    def cmd_start(self, args):
        """Create an order, recruit if needed, assign and show the route.

        Args:
            args: Optional four coordinate tokens.
        """
        tokens = args if args else self._prompt_coordinates()
        values = self.inputs.parse_coordinates(tokens)
        order = self.orders.create_order((values[0], values[1]),
                                         (values[2], values[3]))
        new_rider = self.system.maybe_recruit(self.orders.pending_count())
        rider = self.orders.assign_order(order)
        if rider is None:
            print(f"Order #{order.id} queued: no rider available "
                  f"(funds {self.system.funds}).")
            return

        total = (PathPlanner.distance(rider.position, order.res_pos)
                 + order.distance)
        ticks = PathPlanner.estimate_ticks(total, rider.speed)
        print(self.display.format_order_created(
            order, rider, new_rider, ticks, self.system.funds))
        route = (PathPlanner.plan(rider.position, order.res_pos)
                 + PathPlanner.plan(order.res_pos, order.cus_pos)[1:])
        print("Route map:")
        print(self.display.render_map(self.system.riders, self.orders.all_orders(),
                                      route))

    def cmd_status(self, args):
        """Print funds, time and every rider's status.

        Args:
            args: Ignored.
        """
        print(self.display.format_status(self.system.funds, self.system.time,
                                         self.system.riders))

    def cmd_orders(self, args):
        """Print the order table.

        Args:
            args: Ignored.
        """
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change history of all riders.

        Args:
            args: Ignored.
        """
        print(self.display.format_rider_history(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        print(self.display.render_map(self.system.riders, self.orders.all_orders()))

    def _advance_one_tick(self):
        """Advance the clock, move riders, recruit and assign pending orders."""
        self.system.tick()
        pending = self.orders.pending_count()
        if pending:
            new_rider = self.system.maybe_recruit(pending)
            if new_rider is not None:
                print(f"Recruited rider #{new_rider.rider_id} "
                      f"(funds now {self.system.funds}).")
            for order, rider in self.orders.assign_pending():
                print(f"Order #{order.id} assigned to rider #{rider.rider_id}.")

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.
        """
        count = self.inputs.parse_positive_int(args, 1, MAX_TICK_BATCH)
        for _ in range(count):
            self._advance_one_tick()
        print(f"Time is now tick {self.system.time}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save to {path}: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Print accepted command history.

        Args:
            args: Ignored.
        """
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the command help text.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        globalvar.set_value("running", False)
        print("Goodbye.")


def main():
    """Configure logging and run the interactive application."""
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = DispatchApp()
    except Exception as exc:
        logging.exception("Failed to start system")
        print(f"Startup failed: {exc}", file=sys.stderr)
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
