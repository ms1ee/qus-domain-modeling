"""Command-line entry point for the Food Delivery Order Dispatch System.

Every command entered at the prompt is executed and then the simulation
advances by one tick. Use ``tick N`` to advance several ticks at once.

Run with:  python src/main.py [--debug] [--log-file PATH]
"""

import argparse
import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:  # enables arrow-key command history on platforms that support it
    import readline  # noqa: F401
except ImportError:
    pass

from display import DisplayManager  # noqa: E402
from globalvar import get_value, set_value  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from storage import save_state  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y, 0-800)
  status  (st)         Show funds, riders and their states
  orders  (o)          Show all orders
  riders  (r)          Show every rider status change event
  map     (m)          Show the ASCII map
  tick [n]  (t)        Advance the simulation by n ticks (default 1)
  save [path]          Save state to a JSON file (default dispatch_state.json)
  history (hist)       Show command history
  help    (h, ?)       Show this help
  quit    (q, exit)    Exit the program
Shortcuts: !! repeats the last command, !n repeats history entry n.
"""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, reader=input):
        """Initialise the system, managers and input handling.

        Args:
            reader (callable): Line reader, injectable for testing.
        """
        self.system = init_system()
        self.order_manager = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self.running = True
        self.handlers = {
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
        """Run the main loop until quit, EOF or interrupt."""
        print("Food Delivery Order Dispatch System (type 'help' for commands)")
        while self.running and get_value("running", True):
            try:
                line = self.inputs.read_line()
                if not line:
                    continue
                self.execute(line)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            except Exception as exc:  # keep the simulation alive on errors
                logger.exception("Unexpected error while handling command")
                print(f"Unexpected error: {exc}. The system state was preserved.")
                continue
            if self.running:
                self.advance(1)
        self.system.shutdown()
        self.running = False
        print("Goodbye.")

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line (str): Command text.

        Raises:
            InputError: For unknown commands or invalid arguments.
        """
        name, args = self.inputs.parse_command(line)
        self.handlers[name](args)

    def advance(self, ticks):
        """Advance the simulation and retry pending orders.

        Args:
            ticks (int): Number of ticks to simulate.
        """
        for _ in range(ticks):
            self.system.tick()
            self.order_manager.retry_pending()

    def _cmd_start(self, args):
        """Create an order, assign a rider and show the route."""
        if args:
            tokens = args
        else:
            tokens = self.inputs.ask(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = InputManager.parse_coordinates(tokens)
        order = self.order_manager.create_order(coords)
        rider, new_rider = self.order_manager.assign_order(order)

        lines = [
            f"Order #{order.id} created at tick {order.start_tick}.",
            f"Restaurant grid point: {order.res_pos}   "
            f"Customer grid point: {order.cus_pos}",
            f"New rider added: {'yes' if new_rider else 'no'}",
        ]
        if rider is None:
            lines.append("No rider could be assigned (insufficient funds to "
                         "recruit). The order is queued as pending.")
        else:
            route = ([rider.position]
                     + PathPlanner.plan(rider.position, order.res_pos)
                     + PathPlanner.plan(order.res_pos, order.cus_pos))
            length = PathPlanner.polyline_length(route)
            eta = math.ceil(length / rider.speed) if length else 0
            lines += [
                f"Assigned to rider #{rider.rider_id} at {rider.position}, "
                f"speed {rider.speed} units/tick.",
                f"Route length {length} units, estimated {eta} tick(s) "
                "(estimate ignores queued orders).",
                self.display.render_route(rider, order),
            ]
        print("\n".join(lines))

    def _cmd_status(self, args):
        """Show system status and consistency issues."""
        print(self.display.render_status(self.system))
        issues = self.system.check_consistency()
        if issues:
            print("Consistency warnings:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("Consistency check: OK")

    def _cmd_orders(self, args):
        """Show the order table."""
        print(self.display.render_orders(get_value("orders", []) or []))

    def _cmd_riders(self, args):
        """Show every rider's recorded status changes."""
        print(self.display.render_rider_events(self.system.riders))

    def _cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        orders = [o for o in get_value("orders", []) or [] if o.status != "completed"]
        print(self.display.render_map(self.system.riders, orders))

    def _cmd_tick(self, args):
        """Advance the simulation by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer.") from None
        if not 1 <= count <= 1000:
            raise InputError("Tick count must be between 1 and 1000.")
        self.advance(count)
        print(f"Advanced {count} tick(s); current tick is {get_value('tick', 0)}.")

    def _cmd_save(self, args):
        """Persist the current state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            save_state(path)
        except OSError as exc:
            raise InputError(f"Could not write '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def _cmd_history(self, args):
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, args):
        """Print the command help."""
        print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.running = False
        set_value("running", False)
        print("Exiting dispatch system.")


def main(argv=None):
    """Parse command-line options and start the application.

    Args:
        argv (list[str] | None): Command-line arguments (default sys.argv).

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", default=None, help="write logs to this file")
    options = parser.parse_args(argv)

    level = logging.DEBUG if options.debug else logging.WARNING
    handlers = [logging.StreamHandler(sys.stderr)]
    if options.log_file:
        handlers.append(logging.FileHandler(options.log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )

    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
