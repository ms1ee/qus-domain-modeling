"""Entry point: interactive command-line food delivery dispatch simulator.

Run with ``python src/main.py``. Commands:
    start [rx ry cx cy]  create an order and dispatch it
    status               funds, riders, and rider order lists
    orders               all orders with timing and assignment data
    riders               full status-change log for every rider
    map                  ASCII map with riders and active orders
    tick [n]             advance the simulation by n ticks (default 1)
    save [file]          write state to JSON (default dispatch_state.json)
    history              show recent commands
    help                 show command help
    quit / exit          leave the program
"""

import logging
import math
import sys

from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputError, InputManager
from order import OrderError, OrderManager
from path_planner import PathPlanner, route_length
from system import init_system

DEFAULT_SAVE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands (shortcuts in brackets):
  start [rx ry cx cy]  [s]  Order: restaurant then customer coords (0-800)
  status               [st] Funds, riders, and their order lists
  orders               [o]  All orders with timing and assignment
  riders               [r]  Status-change log for every rider
  map                  [m]  ASCII map of riders and active orders
  tick [n]             [t]  Advance simulation by n ticks (default 1)
  save [file]               Save state to JSON
  history              [h]  Show command history
  help                 [?]  Show this help
  quit                 [q]  Exit (also: exit)"""


class DispatchApp:
    """Interactive application that wires managers together and runs the loop.

    Attributes:
        system: SystemManager for funds, riders, and the clock.
        orders: OrderManager for creating and dispatching orders.
        display: DisplayManager for text output.
        inp: InputManager for parsing and history.
        planner: PathPlanner for route previews.
    """

    def __init__(self):
        """Initialise the system and all managers."""
        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager()
        self.planner = PathPlanner()
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self):
        """Run the read-evaluate-print loop until the system stops running."""
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print(f"Initial funds: {self.system.funds}, riders: {len(self.system.riders)}")
        print("Type 'help' for commands.")
        while get_value("running"):
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                name, args = self.inp.parse(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self._handlers[name](args)
            except (InputError, OrderError, ValueError, LookupError) as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # error recovery keeps the session alive
                logging.getLogger(__name__).exception("Unexpected error in '%s'", line)
                print(f"Unexpected error: {exc}. Attempting state recovery...")
                fixes = self.system.check_consistency()
                print(f"Recovery complete ({fixes} repair(s)).")
        set_value("running", False)

    def _cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_start(self, args):
        """Create an order, dispatch it, and show the planned route."""
        tokens = list(args) if args else self.inp.prompt_coordinates()
        rx, ry, cx, cy = InputManager.parse_coordinates(tokens)
        order = self.orders.create_order((rx, ry), (cx, cy))
        try:
            rider, new_rider = self.orders.dispatch_order(order)
        except OrderError:
            print(f"Order #{order.id} rejected: no rider available.")
            raise

        route = self.planner.plan_multi(rider.position, [order.res_node, order.cus_node])
        length = route_length(rider.position, route)

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant: input ({rx}, {ry}) -> grid cell "
              f"(column {order.res_node[0] // 100}, row {order.res_node[1] // 100}), "
              f"centre {order.res_node}")
        print(f"  Customer:   input ({cx}, {cy}) -> grid cell "
              f"(column {order.cus_node[0] // 100}, row {order.cus_node[1] // 100}), "
              f"centre {order.cus_node}")
        print(f"  New rider added: {'yes, rider #' + str(rider.rider_id) if new_rider else 'no'}"
              if new_rider else "  New rider added: no")
        print(f"  Assigned rider: #{rider.rider_id} (state: {rider.state_name}, "
              f"orders on rider: {len(rider.orders)})")
        if len(rider.orders) > 1:
            print("  Note: rider already has queued orders; the route and time below "
                  "are estimates from the rider's current position.")
        print(self.display.render_route_summary(rider, route, rider.position, length))
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders(),
            route=route,
            start=rider.position,
        ))

    def _cmd_status(self, args):
        """Print funds, rider count, and each rider's state and orders."""
        print(self.display.render_status(
            self.system.funds, self.system.riders, len(self.orders.active_orders())))

    def _cmd_orders(self, args):
        """Print all orders."""
        print(self.display.render_orders(get_value("orders")))

    def _cmd_riders(self, args):
        """Print the status-change log for every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Print the current map with riders and active orders."""
        print(self.display.render_map(self.system.riders, get_value("orders")))

    def _cmd_tick(self, args):
        """Advance the simulation and report newly completed deliveries."""
        count = InputManager.parse_tick_count(args)
        done_before = {o.id for o in get_value("orders") if o.status == "completed"}
        self.system.advance(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")
        for order in get_value("orders"):
            if order.status == "completed" and order.id not in done_before:
                print(f"  Order #{order.id} delivered by rider #{order.rider_id} "
                      f"(time taken {order.time_taken} tick(s)).")

    def _cmd_save(self, args):
        """Save the full system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def _cmd_history(self, args):
        """Print recent commands."""
        history = self.inp.history()[-20:]
        if not history:
            print("No command history yet.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"  {index:>3}. {entry}")

    def _cmd_quit(self, args):
        """Stop the main loop."""
        set_value("running", False)
        print("Goodbye.")


def main():
    """Configure logging and run the interactive application."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
