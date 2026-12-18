"""Entry point: command-line food delivery dispatch simulator.

Run with ``python src/main.py``.
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from path_planner import PathPlanner as _Planner  # noqa: E402,F401
from system import SystemManager, init_system  # noqa: E402

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_ORDER = 2000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer coordinates 0-1000)
  status   (s)         Show system funds, riders and their orders
  orders   (o)         Show all orders
  riders   (r)         Show every rider's status-change log
  map      (m)         Show the ASCII map with riders and active orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [file]          Export state to JSON (default dispatch_state.json)
  history (hist)       Show command history
  help     (h, ?)      Show this help
  quit     (q, exit)   Exit the program
Shortcuts: !! repeats the last command, !n repeats history entry n."""


class Dispatcher:
    """Routes parsed commands to their handlers."""

    def __init__(self) -> None:
        """Initialize all managers and the simulation state."""
        self.system: SystemManager = init_system(CONFIG_PATH)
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
        }

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            name, args = InputManager.resolve_command(line)
            if name is None:
                print(f"Unknown command: '{line.split()[0]}'. Type 'help' for commands.")
                continue
            try:
                self.handlers[name](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the program alive
                logging.getLogger("dispatch").exception("Unexpected error")
                print("An unexpected error occurred; the system state was preserved.")
        self.system.stop()
        print("Goodbye.")

    # ------------------------------------------------------------- commands
    def cmd_start(self, args) -> None:
        """Create an order, recruit if needed, assign it and run it to completion."""
        if not args:
            args = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = InputManager.parse_coordinates(args)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        order = self.orders.create_order(restaurant, customer)
        new_rider = self.system.check_recruitment()
        rider = self.orders.assign_order(order)
        if rider is None:
            self.orders.cancel_order(order)
            raise InputError("No rider is available and funds are insufficient to recruit.")

        print(f"Order #{order.id} created at tick {order.created_tick}.")
        print(f"Restaurant grid position: {order.res_pos}")
        print(f"Customer grid position:   {order.cus_pos}")
        if new_rider is not None:
            print(f"New rider added: Rider #{new_rider.rider_id} "
                  f"(funds now {self.system.funds}).")
        else:
            print("No new rider added.")
        print(f"Assigned to Rider #{rider.rider_id} (speed {rider.speed} units/tick).")

        route = PathPlanner.route_points(rider.position(), [order.res_pos, order.cus_pos])
        length = PathPlanner.route_length(route)
        est_ticks = -(-length // rider.speed) if rider.speed > 0 else 0
        print(f"Direct route: {length} units, estimated {est_ticks} ticks.")
        print(self.display.render_map([rider], [order], route))

        executed = self.system.run_until(
            lambda: order.status == "completed", MAX_TICKS_PER_ORDER
        )
        if order.status == "completed":
            print(f"Order #{order.id} delivered at tick {order.completed_tick} "
                  f"(took {order.time_taken} ticks, efficiency {order.efficiency} units/tick).")
        else:
            print(f"Order #{order.id} not delivered after {executed} ticks; "
                  f"it is still {order.status}. Use 'tick' to continue.")

    def cmd_status(self, args) -> None:
        """Print the system snapshot."""
        problems = self.system.check_consistency()
        print(self.display.render_status(self.system.funds, self.system.riders, problems))

    def cmd_orders(self, args) -> None:
        """Print the order table."""
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args) -> None:
        """Print every rider's status-change history."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            if not args[0].isdigit():
                raise InputError("tick expects a positive integer.")
            count = int(args[0])
            if not 1 <= count <= 10000:
                raise InputError("tick count must be between 1 and 10000.")
        for _ in range(count):
            self.system.advance_tick()
        print(f"Advanced {count} tick(s); current tick is {self.system.tick}.")

    def cmd_save(self, args) -> None:
        """Export the current state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.export_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()


def main() -> int:
    """Configure logging and run the interactive dispatcher.

    Returns:
        Process exit code.
    """
    level = logging.DEBUG if os.environ.get("DISPATCH_DEBUG") else logging.WARNING
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    dispatcher = Dispatcher()
    dispatcher.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
