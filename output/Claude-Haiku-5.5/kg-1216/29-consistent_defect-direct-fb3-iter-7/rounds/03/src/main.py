"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Each loop iteration reads one command, executes it, and then advances the
simulation by one tick (one unit of time).
"""

import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"
CONFIG_FILE = "config.json"
DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands:
  start  (s)   Enter: restaurant_x restaurant_y customer_x customer_y (0-1000)
  status (st)  Show system funds and every rider's state and orders
  orders (o)   Show all orders with timing and distance data
  riders (r)   Show the status-change log for all riders
  map    (m)   Show the ASCII map with riders and active orders
  tick [n] (t) Advance the simulation by n ticks (default 1)
  save [f] (w) Save the system state as JSON (default dispatch_state.json)
  check  (c)   Run system state consistency checks
  history (hi) Show command history;  !! repeats last, !N repeats entry N
  help   (h)   Show this help
  quit   (q)   Exit (also: exit)"""


class DispatchApp:
    """Interactive application wiring all managers together."""

    def __init__(self) -> None:
        """Create the application with all managers and command handlers."""
        self.system = None
        self.orders = None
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
            "check": self.cmd_check,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def setup(self) -> None:
        """Initialise global state and managers."""
        init_system()
        self.system = SystemManager()
        self.system.load_config(CONFIG_FILE)
        self.orders = OrderManager(self.system)

    def run(self) -> None:
        """Run the main command loop until the user quits."""
        self.setup()
        print("Food Delivery Order Dispatch System")
        print(HELP_TEXT)
        while globalvar.get_value("running", False):
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                globalvar.set_value("running", False)
                break
            self.process_line(line)
            self.advance_time()
        print("Goodbye.")

    def process_line(self, line: str) -> None:
        """Parse and execute one command line with error handling.

        Args:
            line: Raw user input.
        """
        try:
            parsed = self.inputs.parse(line)
            if parsed is None:
                return
            command, args = parsed
            self.handlers[command](args)
        except CommandError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # error recovery
            logging.getLogger(__name__).exception("Unexpected error for input %r", line)
            print(f"Unexpected internal error: {exc}. Recovering system state...")
            self.system.repair_state()

    def advance_time(self) -> None:
        """Advance the simulation by one tick and dispatch pending orders."""
        self.system.tick()
        self.orders.dispatch_pending()
        for issue in self.system.check_consistency():
            logging.getLogger(__name__).warning("Consistency: %s", issue)

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: list) -> None:
        """Handle ``start``: create and dispatch an order."""
        if not args:
            args = input("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.inputs.parse_coordinates(args)
        result = self.orders.submit_order(coords)
        order = result["order"]
        rider = result["rider"]

        print(f"Order #{order.id} created.")
        print(f"  Restaurant grid point : {order.res_pos}")
        print(f"  Customer grid point   : {order.cus_pos}")
        if rider is None:
            print(f"  No rider available: order #{order.id} is pending "
                  f"(funds {self.system.funds}, need >= {self.system.recruit_threshold}).")
            return
        print(f"  New rider added       : {'yes' if result['new_rider'] else 'no'}")
        print(f"  Assigned rider        : #{rider.rider_id} at ({rider.x}, {rider.y})")

        route = PathPlanner.plan_route(rider.x, rider.y, *order.res_pos)
        route += PathPlanner.plan_route(*order.res_pos, *order.cus_pos)[1:]
        distance = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(distance, rider.speed)
        print(f"  Speed                 : {rider.speed} units/tick")
        print(f"  Route distance        : {distance} units, estimated time: {ticks} ticks")
        print(self.display.render_map([rider], [order], route=route))

    def cmd_status(self, args: list) -> None:
        """Handle ``status``: print funds and rider snapshot."""
        print(self.display.format_status(self.system.funds, self.system.sim_time,
                                         self.system.riders))

    def cmd_orders(self, args: list) -> None:
        """Handle ``orders``: print all order details."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: list) -> None:
        """Handle ``riders``: print every rider status change."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: list) -> None:
        """Handle ``map``: print the ASCII map."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args: list) -> None:
        """Handle ``tick [n]``: advance the simulation n ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError(f"'{args[0]}' is not an integer.") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise CommandError(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        for _ in range(count):
            self.advance_time()
        print(f"Advanced {count} tick(s). Current tick: {self.system.sim_time}")

    def cmd_save(self, args: list) -> None:
        """Handle ``save [file]``: persist system state to JSON."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise CommandError(f"Could not save to '{path}': {exc}") from None
        print(f"State saved to {path}")

    def cmd_check(self, args: list) -> None:
        """Handle ``check``: run consistency checks."""
        issues = self.system.check_consistency()
        if not issues:
            print("System state is consistent.")
        else:
            print("Consistency issues found:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_history(self, args: list) -> None:
        """Handle ``history``: list previous commands."""
        lines = self.inputs.history_lines()
        print("\n".join(lines) if lines else "No history yet.")

    def cmd_help(self, args: list) -> None:
        """Handle ``help``: print the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args: list) -> None:
        """Handle ``quit``/``exit``: stop the main loop."""
        globalvar.set_value("running", False)


def setup_logging() -> None:
    """Configure file logging for debugging and diagnostics."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    setup_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
