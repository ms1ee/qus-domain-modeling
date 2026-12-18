"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import sys

import globalvar
import system
from config import DEFAULT_SAVE_FILE
from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner, to_cell_index, cell_center

logger = logging.getLogger("dispatch")

BANNER = """Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)
Type 'help' for commands."""

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status  (s)          Show time, funds, riders and their states
  orders               Show all orders
  riders               Show every rider status-change event
  map     (m)          Show the 8x8 cell map
  tick [n]  (t)        Advance the simulation by n ticks (default 1)
  history   (h)        Show command history
  save [file]          Save state to JSON (default {default})
  help    (?)          Show this help
  quit / exit (q/x)    Leave the program
  !!                   Repeat the previous command
""".format(default=DEFAULT_SAVE_FILE)


class DispatchApp:
    """Interactive command loop bound to a :class:`SystemManager`."""

    def __init__(self, input_func=input):
        """Initialise the system and the CLI helpers.

        Args:
            input_func: Callable used to read lines (injectable for testing).
        """
        self.system = system.init_system()
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._input = input_func
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main interactive loop until the system stops."""
        print(BANNER)
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                command = self.inputs.parse(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self._handlers[command.name](command.arguments)
            except Exception:  # Graceful recovery: never crash the loop
                logger.exception("command failed: %s", command.name)
                print("Error: unexpected failure; system state preserved.")
        print("Goodbye.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args):
        """Create an order, dispatch it and show the route."""
        if not args:
            print("Enter: restaurant_x restaurant_y customer_x customer_y (0-800)")
            args = self._input("coords> ").split()
        try:
            values = self.inputs.parse_coordinates(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        res = (values[0], values[1])
        cus = (values[2], values[3])
        riders_before = len(self.system.riders)
        try:
            order = self.system.order_manager.create_order(list(res), list(cus))
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        self.system.dispatch_pending()
        new_rider = len(self.system.riders) > riders_before

        rx, ry = cell_center(res[0]), cell_center(res[1])
        cx, cy = cell_center(cus[0]), cell_center(cus[1])
        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"  Restaurant: input {res} -> cell "
              f"({to_cell_index(res[0])},{to_cell_index(res[1])}) center ({rx},{ry})")
        print(f"  Customer:   input {cus} -> cell "
              f"({to_cell_index(cus[0])},{to_cell_index(cus[1])}) center ({cx},{cy})")
        print(f"  New rider recruited: {'yes' if new_rider else 'no'}")

        if order.assigned_rider_id is None:
            print("  No rider available; order is pending until a rider is hired.")
            return
        rider = self.system.find_rider(order.assigned_rider_id)
        route = self.planner.compute_route((rider.x, rider.y), [(rx, ry), (cx, cy)],
                                           rider.speed)
        print(f"  Assigned to rider {rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Route length: {route.path_length} units, "
              f"estimated time: {route.estimated_time} ticks")
        print(self.display.render_route((rider.x, rider.y), route.waypoints,
                                        (rx, ry), (cx, cy)))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        pending = len(self.system.order_manager.pending_orders())
        print(self.display.format_status(self.system.current_time, self.system.funds,
                                         self.system.riders, pending,
                                         self.system.running_state))

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.format_orders(self.system.order_manager.orders))

    def cmd_riders(self, _args):
        """Print the rider event log."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, _args):
        """Print the 8x8 cell map."""
        print(self.display.render_grid(self.system.riders,
                                       self.system.order_manager.orders))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Input error: tick count must be an integer")
                return
            if not 1 <= count <= 10000:
                print("Input error: tick count must be between 1 and 10000")
                return
        for _ in range(count):
            self.system.tick()
        done = sum(1 for o in self.system.order_manager.orders if o.status == "completed")
        print(f"Advanced {count} tick(s). Time: {self.system.current_time}, "
              f"completed orders: {done}")

    def cmd_history(self, _args):
        """Print the command history."""
        history = self.inputs.command_history
        if not history:
            print("No history.")
            return
        for index, line in enumerate(history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_save(self, args):
        """Save the state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            self.system.save_state(path)
            print(f"State saved to {path}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_help(self, _args):
        """Print help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.running_state = False


def main():
    """Program entry point."""
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
