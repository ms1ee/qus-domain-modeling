"""Entry point: interactive command-line food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

LOG_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "dispatch.log",
)

BANNER = """=====================================================
 Food Delivery Order Dispatch System (8x8 grid, 800x800)
====================================================="""

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer x/y, 0-800)
  status [st]              System funds, riders and their orders
  orders [o]               Details of all orders
  riders [r]               Status-change log of all riders
  map [m]                  ASCII map with riders and active orders
  tick [n] [t]             Advance simulated time by n ticks (default 1)
  save [path] [w]          Save riders/orders/config to a JSON file
  help [h, ?]              Show this help
  quit [q] / exit          Leave the program
  !!                       Repeat the previous command"""


class DispatchApp:
    """Command loop that wires together all system modules."""

    def __init__(self, reader=input, writer=print):
        """Build the application objects.

        Args:
            reader: Callable used to read input lines.
            writer: Callable used to print output lines.
        """
        self.writer = writer
        self.input = InputManager(reader)
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def say(self, text=""):
        """Print a line of output."""
        self.writer(text)

    def run(self):
        """Run the interactive loop until the system is stopped."""
        self.say(BANNER)
        self.say("Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.input.read_line("> ")
            except (EOFError, KeyboardInterrupt):
                self.say()
                break
            except InputError as exc:
                self.say(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                name, args = self.input.parse_command(line)
                self.handlers[name](args)
            except InputError as exc:
                self.say(f"Input error: {exc}")
            except RuntimeError as exc:
                self.say(f"Cannot complete request: {exc}")
            except (ValueError, OSError) as exc:
                self.say(f"Error: {exc}")
            except Exception as exc:  # keep the simulator alive
                logging.exception("Unexpected failure handling '%s'", line)
                self.say(f"Unexpected error: {exc}. State was preserved.")
            self._report_consistency()
        self.say("Goodbye.")

    def _report_consistency(self):
        """Run consistency checks and print any repaired problems."""
        for problem in self.system.check_consistency():
            self.say(f"Warning (auto-repaired): {problem}")

    def _cmd_start(self, args):
        """Create an order, assign it and show the route map."""
        coords = self.input.read_order_coordinates(args)
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        order = self.orders.create_order(res_pos, cus_pos)
        rider, new_rider = self.orders.assign_order(order)

        self.say(f"Order #{order.id} accepted.")
        self.say(f"Restaurant grid point : {order.res_pos}")
        self.say(f"Customer grid point   : {order.cus_pos}")
        if new_rider:
            self.say(f"New rider added       : yes (rider #{rider.rider_id}"
                     " is new)" if rider.rider_id == self.system.riders[-1].rider_id
                     else "New rider added       : yes")
        else:
            self.say("New rider added       : no")
        self.say(f"Assigned to rider #{rider.rider_id}")

        stops = [order.res_pos, order.cus_pos]
        route = PathPlanner.plan_multi(rider.position, stops)
        points = [rider.position] + route
        distance = PathPlanner.route_length(points)
        eta = PathPlanner.estimate_ticks(distance, rider.speed)
        self.say(self.display.format_assignment(rider, order, distance, eta))
        self.say(self.display.render_map(
            riders=[rider], orders=[order], route=points))

    def _cmd_status(self, args):
        """Print the system snapshot."""
        self.say(self.display.format_status(
            self.system.funds, self.system.riders, self.system.tick,
            len(self.orders.active_orders())))

    def _cmd_orders(self, args):
        """Print the table of all orders."""
        self.say(self.display.format_orders(self.orders.all_orders()))

    def _cmd_riders(self, args):
        """Print the chronological rider status-change log."""
        self.say(self.display.format_rider_log(self.system.riders))

    def _cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        self.say(self.display.render_map(
            riders=self.system.riders, orders=self.orders.active_orders()))

    def _cmd_tick(self, args):
        """Advance simulated time and print resulting events."""
        count = self.input.parse_tick_count(args)
        events = self.system.advance(count)
        for entry in events:
            self.say(self.display.format_event(entry))
        if not events:
            self.say("No rider events during this period.")
        self.say(f"Simulated tick is now {self.system.tick}.")

    def _cmd_save(self, args):
        """Save the simulation snapshot to a JSON file."""
        path = self.input.parse_save_path(args)
        self.system.save_state(path)
        self.say(f"State saved to {path}.")

    def _cmd_help(self, args):
        """Print the command list."""
        self.say(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()


def main():
    """Configure logging, initialise the system and run the command loop.

    Returns:
        int: Process exit status.
    """
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    init_system()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
