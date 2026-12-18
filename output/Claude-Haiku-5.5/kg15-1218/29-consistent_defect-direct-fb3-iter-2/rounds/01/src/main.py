"""Command-line entry point for the Food Delivery Order Dispatch System.

Run with::

    python src/main.py [--config CONFIG.json] [--debug]

Each ``start`` command accepts an order and runs the simulation until the
order is delivered. The ``tick`` command advances the clock manually.
"""

import argparse
import logging
import os
import sys

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from display_manager import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputManager
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch.main")

DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_MANUAL_TICKS = 1000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)
  status  (s)          Show funds, riders and their orders
  orders  (o)          Show all orders and their statistics
  riders  (r)          Show every rider status change log
  map     (m)          Show the ASCII map with riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [file] (sv)     Save state as JSON (default dispatch_state.json)
  history (hist)       Show command history
  !!                   Repeat the previous command
  help    (h, ?)       Show this help
  quit    (q), exit(e) Exit the program"""


class Application:
    """Interactive command loop bound to a SystemManager.

    Attributes:
        system: SystemManager instance.
        display: DisplayManager used for rendering output.
        inp: InputManager handling parsing and history.
        handlers: Mapping of canonical command names to handler methods.
    """

    def __init__(self, system):
        """Create the application around an initialised system.

        Args:
            system: SystemManager returned by ``init_system``.
        """
        self.system = system
        self.display = DisplayManager()
        self.inp = InputManager()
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
        """Run the read-evaluate-print loop until the system stops."""
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while get_value("running", True):
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args = self.inp.resolve(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            if not command:
                continue
            handler = self.handlers.get(command)
            if handler is None:
                print(f"Unknown command '{command}'. Type 'help' for commands.")
                continue
            try:
                handler(args)
                self.inp.record(line if line.strip() != "!!"
                                else self.inp.history[-1])
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected error while running '%s'",
                                 command)
                print("An unexpected error occurred; system state was kept.")
                self.system.check_consistency()
        print("Goodbye.")

    def _find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        return self.system.find_rider(rider_id) if rider_id else None

    def cmd_start(self, args):
        """Place an order, recruit if needed, and run until it is delivered."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inp.prompt_coordinates()
            if coords is None:
                print("Order input cancelled.")
                return

        order = self.system.order_manager.create_order(coords)
        new_rider = self.system.try_recruit()
        self.system.order_manager.assign_pending()

        rx, ry = coords[0], coords[1]
        cx, cy = coords[2], coords[3]
        print(f"Order #{order.id} created.")
        print(f"  Restaurant input ({rx}, {ry}) -> grid corner "
              f"{order.res_pos}, cell center "
              f"({PathPlanner.cell_center(order.res_pos[0])}, "
              f"{PathPlanner.cell_center(order.res_pos[1])})")
        print(f"  Customer input ({cx}, {cy}) -> grid corner "
              f"{order.cus_pos}, cell center "
              f"({PathPlanner.cell_center(order.cus_pos[0])}, "
              f"{PathPlanner.cell_center(order.cus_pos[1])})")
        if new_rider is not None:
            print(f"  New rider #{new_rider.rider_id} recruited "
                  f"(cost {self.system.recruit_cost}, "
                  f"funds now {self.system.funds}).")
        else:
            print("  No new rider added.")
        if order.status == "pending":
            print("  No rider available yet; the order is queued.")
        else:
            print(f"  Assigned to rider #{order.rider_id}.")

        ticks = self.system.run_until_order_done(order)
        rider = self._find_rider(order.rider_id)
        speed = rider.speed if rider else "-"
        rider_text = f"#{rider.rider_id}" if rider else "-"
        print(f"  Rider {rider_text} speed: {speed} units/tick")
        if order.status == "completed":
            print(f"  Delivered at tick {order.complete_time} "
                  f"(time taken {order.time_taken} ticks, distance "
                  f"{order.distance}, efficiency {order.efficiency} "
                  f"units/tick).")
        else:
            print(f"  Order still in progress after {ticks} ticks; "
                  f"use 'tick' to continue.")
        print("Route map (* = route, S = restaurant, C = customer, R = rider):")
        riders = [rider] if rider else []
        print(self.display.render_map(riders=riders, orders=[order],
                                      route=order.route))

    def cmd_status(self, args):
        """Show the system snapshot."""
        print(self.display.show_status(self.system.funds, self.system.riders(),
                                       self.system.tick_count,
                                       self.system.check_consistency()))

    def cmd_orders(self, args):
        """Show all orders."""
        print(self.display.show_orders(get_value("orders", [])))

    def cmd_riders(self, args):
        """Show every rider's status change log."""
        print(self.display.show_rider_logs(self.system.riders()))

    def cmd_map(self, args):
        """Show the current map with riders and active orders."""
        orders = [o for o in get_value("orders", []) if o.is_active()]
        route = [p for o in orders for p in o.route]
        print(self.display.render_map(riders=self.system.riders(),
                                      orders=orders, route=route))

    def cmd_tick(self, args):
        """Advance the simulation manually by one or more ticks."""
        count = 1
        if args:
            count = InputManager.parse_integer(args[0], "tick count")
            if not 1 <= count <= MAX_MANUAL_TICKS:
                raise ValueError(
                    f"tick count must be between 1 and {MAX_MANUAL_TICKS}")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.tick_count}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        self.system.save_state(path)
        print(f"State saved to {os.path.abspath(path)}.")

    def cmd_history(self, args):
        """Print the command history."""
        if not self.inp.history:
            print("No commands in history.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:>3}  {line}")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        set_value("running", False)


def parse_arguments(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        argparse.Namespace with ``config`` and ``debug`` attributes.
    """
    parser = argparse.ArgumentParser(
        description="Food Delivery Order Dispatch System simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    options = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    system = init_system(options.config)
    Application(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
