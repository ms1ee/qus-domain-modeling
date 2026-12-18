"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py``. The main loop reads commands; simulated
time advances only through the ``tick`` command (each tick moves every
rider once).
"""

import logging
import math
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import config  # noqa: E402
import globalvar  # noqa: E402
import storage  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (s)   Create an order: restaurant then customer (0-800)
  status               (st)  Funds, riders and their orders
  orders               (o)   All order details
  riders               (r)   Rider status-change history
  map                  (m)   ASCII map of riders and orders
  tick [n]             (t)   Advance simulated time by n ticks (default 1)
  save [file]                Save state to JSON (default from config)
  history              (hi)  Show command history
  help                 (h,?) Show this help
  quit                 (q,exit) Exit the program
  !!                         Repeat the previous command"""


def setup_logging(log_path):
    """Configure file logging (DEBUG) and console logging (WARNING).

    Args:
        log_path: Path of the log file.
    """
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:
        print(f"Warning: cannot open log file {log_path}: {exc}")
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.WARNING)
    console.setFormatter(formatter)
    root.addHandler(console)


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self):
        """Initialise the system and the interactive components."""
        self.system = init_system()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.input = InputManager()
        self.planner = PathPlanner()
        self.commands = {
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
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print(HELP_TEXT)
        while self.system.running:
            try:
                line = self.input.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = self.input.expand_history(line)
            if not line:
                continue
            name, args = self.input.parse_command(line)
            if name is None:
                print(f"Unknown command: '{line.split()[0]}'. "
                      "Type 'help' for the command list.")
                continue
            try:
                self.commands[name](args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unexpected error running '%s'", name)
                print("An unexpected error occurred; system state preserved.")
        logger.info("Dispatch simulator exited")
        print("Goodbye.")

    def cmd_start(self, args):
        """Create an order, assign a rider and show the planned route."""
        if args:
            tokens = args
        else:
            tokens = self.input.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = self.input.parse_coordinates(tokens)
        order = self.orders.create_order(values[0:2], values[2:4])
        new_rider = self.system.check_recruitment()
        res_cell = order.res_cell
        cus_cell = order.cus_cell
        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(f"  Restaurant input ({order.res_pos[0]},{order.res_pos[1]})"
              f" -> grid cell centre {res_cell}")
        print(f"  Customer input ({order.cus_pos[0]},{order.cus_pos[1]})"
              f" -> grid cell centre {cus_cell}")
        if new_rider is not None:
            print(f"New rider added: #{new_rider.rider_id} "
                  f"(funds now {self.system.funds})")
        else:
            print(f"No new rider added (funds {self.system.funds}, "
                  f"threshold {config.CONFIG['recruit_threshold']})")
        rider = self.orders.assign_order(order)
        if rider is None:
            print("No rider is available yet; the order is pending.")
            return
        route = self.planner.plan_route(
            (rider.x, rider.y), [res_cell, cus_cell])
        distance = self.planner.path_length((rider.x, rider.y), route)
        eta = math.ceil(distance / rider.speed) if distance else 0
        print(self.display.render_route_summary(rider, order, route, eta))
        print(self.display.render_map(
            riders=self.system.list_riders(),
            orders=[order],
            route=[(rider.x, rider.y)] + route))

    def cmd_status(self, args):
        """Show the system funds, riders and their order lists."""
        print(self.display.render_status(
            self.system.funds, self.system.list_riders(),
            self.orders.active_orders()))
        pending = sum(1 for order in self.orders.active_orders()
                      if order.status == "pending")
        print(f"Pending orders: {pending}")
        print(f"Simulated tick: {self.system.tick_count}")

    def cmd_orders(self, args):
        """Show details of all orders."""
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Show the status-change history of all riders."""
        print(self.display.render_rider_log(self.system.list_riders()))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=self.system.list_riders(),
            orders=self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = self.input.parse_positive_int(args, default=1)
        completed_before = sum(1 for order in self.orders.all_orders()
                               if order.status == "completed")
        for _ in range(count):
            self.system.check_recruitment()
            self.orders.assign_pending()
            self.system.tick()
        completed_after = sum(1 for order in self.orders.all_orders()
                              if order.status == "completed")
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.tick_count}. Orders completed: "
              f"{completed_after - completed_before}. "
              f"Funds: {self.system.funds}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else config.CONFIG["state_file"]
        if not os.path.isabs(path):
            path = os.path.join(ROOT_DIR, path)
        storage.save_state(path, self.system, self.orders)
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Print the list of commands entered so far."""
        if not self.input.history:
            print("No command history.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the simulation loop."""
        self.system.stop()


def main():
    """Program entry point."""
    config.load_config(os.path.join(ROOT_DIR, "config.json"))
    setup_logging(os.path.join(ROOT_DIR, config.CONFIG["log_file"]))
    logger.info("Dispatch simulator starting")
    app = DispatchApp()
    app.run()
    globalvar.set_value("running", False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
