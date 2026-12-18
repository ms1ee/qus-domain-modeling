"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--debug]
"""

import logging
import os
import sys

import config
from display_manager import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import init_system

logger = logging.getLogger("dispatch")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DEFAULT_SNAPSHOT = "dispatch_snapshot.json"


class DispatchApp:
    """Wires the managers together and runs the interactive command loop."""

    def __init__(self, reader=input, writer=print):
        """Initialise configuration, system state and command handlers.

        Args:
            reader: Callable used to read input lines.
            writer: Callable used to print output lines.
        """
        config.load_config(CONFIG_PATH)
        self.system = init_system()
        self.order_manager = OrderManager(self.system)
        self.inputs = InputManager(reader)
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.out = writer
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

    # ----- helpers -------------------------------------------------------

    def _advance(self, ticks):
        """Advance the simulation and report deliveries."""
        for _ in range(ticks):
            delivered = self.system.tick()
            for order in delivered:
                self.out(f"  [tick {self.system.tick_count}] Order #{order.id} "
                         f"delivered by rider #{order.rider_id}.")

    def _planned_points(self, rider, order):
        """Return the estimated route: rider -> restaurant -> customer."""
        start = PathPlanner.snap_to_node(rider.x, rider.y)
        leg_one = self.planner.plan(start, order.res_pos)
        leg_two = self.planner.plan(order.res_pos, order.cus_pos)
        return [start] + leg_one + leg_two

    def _run_until_delivered(self, order):
        """Run ticks until ``order`` is delivered or the tick limit is hit."""
        limit = int(config.get("max_ticks_per_order"))
        elapsed = 0
        while order.status != "completed" and elapsed < limit:
            self._advance(1)
            elapsed += 1
        if order.status == "completed":
            self.out(f"Order #{order.id} delivered at tick {order.complete_time}: "
                     f"time taken {order.duration} ticks, distance {order.distance}, "
                     f"efficiency {order.efficiency} units/tick.")
        else:
            self.out(f"Order #{order.id} not delivered within {limit} ticks; "
                     "it remains in progress.")

    def _report_consistency(self):
        """Print any consistency problems that were repaired."""
        issues = self.system.check_consistency(repair=True)
        for issue in issues:
            self.out(f"  [consistency] {issue} (repaired)")

    # ----- command handlers ---------------------------------------------

    def cmd_start(self, args):
        """Create an order, assign a rider and run until delivery."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            self.out("Enter restaurant and customer coordinates (integers 0-800):")
            coords = self.inputs.prompt_coordinates()
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])

        order = self.order_manager.create_order(res_pos, cus_pos)
        rider, recruited = self.order_manager.assign_order(order)
        if rider is None:
            self.out(f"Order #{order.id} rejected: no rider available "
                     f"(funds {self.system.funds}, recruit cost "
                     f"{config.get('recruit_cost')}).")
            return

        self.out(f"Order #{order.id} accepted.")
        self.out(f"  Restaurant grid position: {order.res_pos} "
                 f"(input {order.raw_res})")
        self.out(f"  Customer grid position:   {order.cus_pos} "
                 f"(input {order.raw_cus})")
        if recruited:
            self.out(f"  New rider #{rider.rider_id} recruited. "
                     f"System funds now {self.system.funds}.")
        self.out(f"  Assigned rider #{rider.rider_id} at ({rider.x},{rider.y}), "
                 f"speed {rider.speed} units/tick, state "
                 f"{STATE_NAMES.get(rider.state, 'unknown')}, "
                 f"orders on rider {len(rider.orders)}.")

        points = self._planned_points(rider, order)
        self.out(self.display.format_route_summary(points, rider.speed, rider.rider_id))
        self.out(self.display.render_map(riders=[rider], orders=[order], route=points))
        self.out("Simulating delivery...")
        self._run_until_delivered(order)
        self._report_consistency()

    def cmd_status(self, _args):
        """Show funds, tick, riders and their orders."""
        self.out(self.display.format_status(self.system.funds, self.system.tick_count,
                                            self.system.riders))
        self._report_consistency()

    def cmd_orders(self, _args):
        """Show all orders."""
        orders = _all_orders()
        self.out(self.display.format_orders(orders))

    def cmd_riders(self, _args):
        """Show the status change log of all riders."""
        self.out(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        active = [order for order in _all_orders()
                  if order.status not in ("completed", "rejected")]
        self.out(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_count(args, default=1, maximum=10000)
        self._advance(count)
        self.out(f"Advanced {count} tick(s); now at tick {self.system.tick_count}.")

    def cmd_save(self, args):
        """Save a JSON snapshot of the simulation."""
        path = args[0] if args else DEFAULT_SNAPSHOT
        self.system.save_snapshot(path)
        self.out(f"Snapshot saved to {path}.")

    def cmd_history(self, _args):
        """Show previously entered commands."""
        if not self.inputs.history:
            self.out("No history yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            self.out(f"  {index:>3}  {line}")

    def cmd_help(self, _args):
        """Show the command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.shutdown()

    # ----- main loop -----------------------------------------------------

    def run(self):
        """Run the interactive command loop until quit or end of input."""
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            try:
                command, args = self.inputs.parse_command(line)
            except InputError as exc:
                self.out(f"Error: {exc}")
                continue
            if command is None:
                continue
            try:
                self.handlers[command](args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            except Exception:  # pylint: disable=broad-except
                logger.exception("Command '%s' failed", command)
                self.out("Unexpected error while processing the command; "
                         "checking system state.")
                self._report_consistency()
        self.out("Goodbye.")


def _all_orders():
    """Return the global order history."""
    import globalvar  # pylint: disable=import-outside-toplevel
    return globalvar.get_value("orders", []) or []


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    level = logging.DEBUG if "--debug" in argv else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
