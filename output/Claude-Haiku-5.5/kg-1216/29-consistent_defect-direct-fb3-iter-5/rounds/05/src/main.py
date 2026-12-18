"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py

Simulated time advances only through the ``tick`` command. Each tick moves
every rider one step (speed units) along the street grid.
"""

import logging
import math
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from persistence import save_state
from system import init_system

try:  # Enables arrow-key editing and history on supported platforms.
    import readline  # noqa: F401
except ImportError:
    pass

logger = logging.getLogger("dispatch")

BANNER = """
=== Food Delivery Dispatch Simulator ===
Type 'help' for commands. Coordinates are integers in 0-800.
"""

HELP_TEXT = """
Commands (shortcut in parentheses):
  start (s) [rx ry cx cy]  Create an order: restaurant x y, customer x y.
                           Prompts for the values if not given.
  status (st)              Funds, riders, their positions, states and orders.
  orders (o)               Table of all orders with distance and time taken.
  riders (r)               Full status-change log for every rider.
  map (m)                  ASCII map with riders, restaurants and customers.
  tick (t) [n]             Advance simulated time by n ticks (default 1).
  save [path]              Save the simulation state to a JSON file.
  history (h)              Show previously entered commands.
  !! / !n                  Repeat the last command / command number n.
  help (?)                 Show this help.
  quit (q) / exit          Leave the program.
"""


class DispatchApp:
    """Wires the managers together and runs the interactive command loop."""

    def __init__(self, input_func=input):
        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.inputs = InputManager(input_func)
        self.display = DisplayManager()
        self.running = True

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        print(BANNER)
        while self.running and self.system.running:
            try:
                command, args = self.inputs.read_command("dispatch> ")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            except CommandError as exc:
                print(f"Error: {exc}")
                continue

            if not command:
                continue
            try:
                self.dispatch(command, args)
            except CommandError as exc:
                print(f"Error: {exc}")
            except Exception:  # Error recovery: keep the simulation alive.
                logger.exception("Unexpected error while running '%s'", command)
                print("An internal error occurred; the state was preserved. "
                      "See dispatch.log for details.")
                self.system.check_consistency(repair=True)

    def dispatch(self, command, args):
        """Route a canonical command name to its handler."""
        handlers = {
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
        handlers[command](args)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, recruit a rider if needed and show the route."""
        if not args:
            text = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            args = text.split()
        values = InputManager.parse_coordinates(args)
        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])

        order = self.orders.create_order(res_pos, cus_pos)
        pending = len(self.orders.pending_orders())
        new_rider = self.system.try_recruit(pending)
        self.orders.assign_pending()

        print(f"Order #{order.id} created.")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")
        if new_rider is not None:
            print(f"  New rider recruited: R{new_rider.rider_id} "
                  f"(cost {config.RECRUIT_COST}, funds now {self.system.funds})")
        else:
            print("  No new rider recruited.")

        if order.rider_id is None:
            print("  Order is pending: no rider is available "
                  f"(funds {self.system.funds}).")
            return

        rider = next(r for r in self.system.riders if r.rider_id == order.rider_id)
        queued = len(rider.active_orders()) - 1
        print(f"  Assigned to rider R{rider.rider_id}"
              + (f" (queued behind {queued} order(s))" if queued > 0 else ""))
        route = PathPlanner.plan_route((rider.x, rider.y),
                                       [order.res_pos, order.cus_pos])
        print("  " + DisplayManager.render_route_summary(rider, route, rider.speed))
        print(DisplayManager.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args):
        """Print funds, riders and their order lists."""
        print(DisplayManager.render_status(self.system.funds, self.system.riders,
                                           self.system.tick))

    def cmd_orders(self, args):
        """Print the table of all orders."""
        print(DisplayManager.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change log for every rider."""
        print(DisplayManager.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.orders.all_orders()
                  if o.status != config.ORDER_COMPLETED]
        print(DisplayManager.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args):
        """Advance simulated time and report newly completed orders."""
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            self.system.advance_tick()
            tick = self.system.tick
            completed = [o for o in self.orders.all_orders()
                         if o.completed_tick == tick]
            for order in completed:
                print(f"tick {tick}: order #{order.id} delivered by "
                      f"R{order.rider_id} (time taken {order.time_taken} ticks, "
                      f"efficiency {order.efficiency})")
            issues = self.system.check_consistency(repair=True)
            for issue in issues:
                print(f"  [repaired] {issue}")
        print(f"Current tick: {self.system.tick}")

    def cmd_save(self, args):
        """Save the simulation state to JSON."""
        path = args[0] if args else config.STATE_FILE
        try:
            save_state(path)
        except OSError as exc:
            raise CommandError(f"could not save to '{path}': {exc}") from None
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Print the numbered command history."""
        if not self.inputs.history:
            print("No commands entered yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.running = False
        self.system.stop()
        print("Goodbye.")


def setup_logging():
    """Configure file logging for debugging."""
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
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
