"""Command-line entry point of the food delivery dispatch simulator.

Run from the repository root with::

    python src/main.py [--config FILE] [--save FILE] [--debug]

Menu commands (shortcut in brackets):

* ``start`` [1]   enter restaurant and customer coordinates
* ``status`` [2]  funds, time, riders and their orders
* ``orders`` [3]  table of all orders
* ``riders`` [4]  status-change log of every rider
* ``map`` [5]     ASCII map with riders and orders
* ``tick [n]`` [6] advance the simulation by n ticks (default 1)
* ``history``     list previous commands; ``!!`` and ``!n`` repeat them
* ``help`` [h]    show the menu
* ``quit`` [q]    exit the program
"""

import argparse
import logging
import math
import sys

import globalvar
import system
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start  [1]  Enter: restaurant_x restaurant_y customer_x customer_y (0-800)
  status [2]  Funds, time, riders, their states and orders
  orders [3]  Details of all orders
  riders [4]  Status-change log of every rider
  map    [5]  ASCII street map
  tick   [6]  Advance time: 'tick [n]' (default 1)
  history     Show command history; '!!' or '!n' to repeat
  help   [h]  Show this menu
  quit   [q]  Exit"""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self, save_path=None):
        """Create the application.

        Args:
            save_path: Optional JSON file written when the program exits.
        """
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.save_path = save_path
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the interactive main loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                parsed = self.inputs.read_command()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if parsed is None:
                continue
            command, args = parsed
            try:
                self.handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except EOFError:
                print()
                break
            except Exception:  # error recovery keeps the session alive
                logger.exception("command %s failed", command)
                print("An unexpected error occurred; the system state was kept.")
        self.shutdown()

    def shutdown(self):
        """Save the state snapshot when a save path was requested."""
        if self.save_path:
            try:
                self.system.save_state(self.save_path)
                print(f"State saved to {self.save_path}")
            except OSError as exc:
                print(f"Could not save state: {exc}")

    def cmd_start(self, args):
        """Create an order, assign a rider and show the route map."""
        if args:
            text = " ".join(args)
        else:
            text = input("Enter restaurant_x restaurant_y customer_x customer_y: ")
        coordinates = self.inputs.parse_coordinates(text)
        order = self.orders.create_order(coordinates)
        try:
            new_rider = self.system.ensure_capacity()
            rider = self.orders.assign_order(order)
        except Exception:
            self.orders.cancel_order(order)
            raise
        if rider is None:
            self.orders.cancel_order(order)
            print("No rider can take this order (funds too low or all riders full).")
            return

        res, cus = order.res_pos, order.cus_pos
        waypoints = self.planner.plan_multi(rider.position, [res, cus])
        length = PathPlanner.path_length(rider.position, waypoints)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        queued = len(rider.orders) - 1

        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant: ({res[0]},{res[1]}) grid {res[0] // 100},{res[1] // 100}")
        print(f"  Customer:   ({cus[0]},{cus[1]}) grid {cus[0] // 100},{cus[1] // 100}")
        if new_rider is not None:
            print(f"  New rider added: Rider {rider.rider_id}. Funds now {self.system.funds}.")
        else:
            print("  New rider added: no.")
        print(f"  Assigned rider: {rider.rider_id}, speed {rider.speed} units/tick")
        print(f"  Route length {length} units, estimated time {eta} ticks"
              f" (orders ahead in queue: {max(queued, 0)})")
        route = [rider.position] + waypoints
        print(self.display.render_map(
            self.system.riders(), self.orders.active_orders(), route=route))

    def cmd_status(self, args):
        """Print funds, time and every rider's state and orders."""
        print(self.display.status_text(
            self.system.funds, self.system.time, self.system.riders()))

    def cmd_orders(self, args):
        """Print the details of all orders."""
        print(self.display.orders_text(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change history of all riders."""
        print(self.display.riders_text(self.system.riders()))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders(), self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = self.inputs.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Time {self.system.time}, "
              f"funds {self.system.funds}, riders {len(self.system.riders())}.")

    def cmd_history(self, args):
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the command menu."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameter overrides")
    parser.add_argument("--save", help="write a JSON state snapshot on exit")
    parser.add_argument("--log-file", help="write log output to this file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )
    try:
        system.init_system(args.config)
    except (OSError, ValueError) as exc:
        print(f"Configuration problem ({exc}); using default parameters.")
        system.init_system(None)
    globalvar.set_value("running", True)
    app = DispatchApp(save_path=args.save)
    try:
        app.run()
    except KeyboardInterrupt:
        print()
        app.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
