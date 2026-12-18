"""Entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import sys

import constants as C
import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order_model import ORDER_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import apply_config, init_system

logger = logging.getLogger("dispatch")

WELCOME = ("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units).\n"
           "Type 'help' for commands.")


class App:
    """Interactive command loop tying all modules together."""

    def __init__(self):
        self.system = init_system()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._handlers = {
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the command loop until quit, EOF or interrupt."""
        print(WELCOME)
        while globalvar.get_value("running", True):
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception:
                logger.exception("unexpected error handling %r", line)
                self.system.recover()
                print("An unexpected error occurred; the system state was "
                      "recovered. See dispatch.log for details.")
        print("Goodbye.")

    def execute(self, line):
        """Parse and run one command line."""
        command, args = self.inputs.parse_command(line)
        if command is None:
            return
        self._handlers[command](args)

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.system.orders
                if o.status != ORDER_COMPLETED]

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Place an order, assign it and show the rider's route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        result = self.system.submit_order(coords[:2], coords[2:])
        order = result["order"]
        rider = result["rider"]
        rx, ry = order.raw_restaurant
        cx, cy = order.raw_customer
        print(f"Order {order.id} created.")
        print(f"  Restaurant input ({rx}, {ry}) -> grid centre "
              f"{order.restaurant}")
        print(f"  Customer   input ({cx}, {cy}) -> grid centre "
              f"{order.customer}")
        if result["new_rider_id"] is not None:
            print(f"  New rider added: rider {result['new_rider_id']} "
                  f"(funds now {self.system.funds})")
        else:
            print("  No new rider added.")
        if rider is None:
            print("  No rider is available; the order is pending and will "
                  "be dispatched when a rider frees up.")
            return
        start = rider.position()
        waypoints = self.planner.plan_route(
            start, [order.restaurant, order.customer])
        distance = self.planner.route_length(start, waypoints)
        eta = self.planner.estimate_ticks(distance, rider.speed)
        print(f"  Assigned to rider {rider.rider_id} "
              f"(speed {rider.speed} units/tick, "
              f"{STATE_NAMES.get(rider.state, '?')})")
        print(f"  Route distance {distance} units, estimated {eta} ticks")
        print(self.display.render_map(
            riders=self.system.riders,
            orders=[order],
            route=[start] + waypoints))

    def cmd_status(self, args):
        """Show funds, clock, pending orders and every rider."""
        print(self.display.format_status(
            self.system.funds, self.system.tick, self.system.riders,
            len(self.system.pending_orders)))

    def cmd_orders(self, args):
        """Show the details of all orders."""
        print(self.display.format_orders(self.system.orders))

    def cmd_riders(self, args):
        """Show the status change log of every rider."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and open orders."""
        print(self.display.render_map(self.system.riders,
                                      self.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulated clock by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for event in self.system.advance(count):
            print(event)
        print(f"Clock at tick {self.system.tick}; funds {self.system.funds}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else C.STATE_FILE
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_history(self, args):
        """Show the command history."""
        print(self.inputs.format_history())

    def cmd_help(self, args):
        """Show the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main():
    """Configure logging, load configuration and run the simulator.

    Returns:
        Process exit code.
    """
    try:
        logging.basicConfig(
            filename=C.LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    apply_config(C.CONFIG_FILE)
    App().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
