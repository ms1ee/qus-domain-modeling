"""Command-line entry point for the Food Delivery Order Dispatch System.

Run from the project root with:
    python src/main.py [config.json]

Main loop: each accepted ``tick`` command advances simulated time by one
unit (or n units with ``tick n``), moving every rider along the street grid.
"""

import logging
import math
import sys

import system
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderError, OrderManager
from pathplanner import PathPlanner, snap

logger = logging.getLogger("dispatch.main")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Map is 8x8 cells (800x800 units)."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order; prompts if coordinates omitted.
  status               (st) Funds, riders, states and order lists.
  orders               (o)  All orders with timing and assignment.
  riders               (r)  Full status-change log for every rider.
  map                  (m)  ASCII map with riders, restaurants and customers.
  tick [n]             (t)  Advance simulated time by n ticks (default 1).
  save [file]          (w)  Save state to JSON (default dispatch_state.json).
  history              (hist) Show command history.
  help                 (h,?) Show this help.
  quit                 (q, exit) Exit the program."""


class App:
    """Interactive command loop that wires the modules together."""

    def __init__(self):
        """Create input, display and order-management components."""
        self.inp = InputManager()
        self.display = DisplayManager()
        self.orders = OrderManager()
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
        """Run the main loop until the system stops or input ends."""
        print(BANNER)
        while system.is_running():
            try:
                line = self.inp.read_command("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.dispatch(line)
            except (InputError, OrderError) as exc:
                print(f"Error: {exc}")
            except Exception:  # keep the simulation alive on unexpected errors
                logger.exception("unexpected error handling command %r", line)
                print("Unexpected internal error (logged). System state preserved.")

    def dispatch(self, line):
        """Parse a command line and invoke the matching handler."""
        command, args = self.inp.parse(line)
        handler = self.commands.get(command)
        if handler is None:
            raise InputError(f"unknown command '{command}'. Type 'help' for the list.")
        handler(args)

    def cmd_start(self, args):
        """Create an order, assign a rider and show the planned route."""
        coords = self.inp.parse_coordinates(args) if args else self.inp.prompt_coordinates()
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        order, rider, added = self.orders.create_order(res_pos, cus_pos)

        start = (snap(rider.x), snap(rider.y))
        route_points = [start]
        current = start
        for target in (order.res_pos, order.cus_pos):
            route_points.extend(PathPlanner.route(current, target))
            current = target
        length = PathPlanner.route_length(route_points)
        eta = math.ceil(length / rider.speed) if length else 0
        queued = len(rider.orders) - 1

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant grid location: {order.res_pos}")
        print(f"  Customer grid location:   {order.cus_pos}")
        print(f"  New rider added: {'yes' if added else 'no'}")
        print(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Estimated time: {eta} ticks for {length} units"
              + (f" (queued behind {queued} order(s), not included)" if queued > 0 else ""))
        print("  Route map:")
        print(self.display.render_map(route=route_points))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        print(self.display.status_text())

    def cmd_orders(self, _args):
        """Print the table of all orders."""
        print(self.display.orders_text())

    def cmd_riders(self, _args):
        """Print the status-change log for every rider."""
        print(self.display.riders_text())

    def cmd_map(self, _args):
        """Print the current map with riders and active orders."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Advance simulated time by one or more ticks."""
        count = InputManager.parse_int(args[0], "tick count") if args else 1
        if not 1 <= count <= 10000:
            raise InputError("tick count must be between 1 and 10000")
        for _ in range(count):
            system.tick_once()
        busy = sum(1 for r in system.globalvar.get_value("riders", []) if r.orders)
        print(f"Advanced {count} tick(s). Now at tick {system.globalvar.get_value('tick', 0)}. "
              f"Busy riders: {busy}. Funds: {system.get_funds()}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not write '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, _args):
        """Print the command history of this session."""
        if not self.inp.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, _args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        system.stop()
        print("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``. The first
            argument, if given, is a JSON configuration file path.

    Returns:
        Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if argv and not system.load_config(argv[0]):
        print(f"Warning: could not read configuration '{argv[0]}'; using defaults.")
    system.init_system()
    App().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
