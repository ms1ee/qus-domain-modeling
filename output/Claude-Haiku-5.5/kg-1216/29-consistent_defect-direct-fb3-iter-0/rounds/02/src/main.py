"""Command-line entry point for the Food Delivery Order Dispatch System.

Run with ``python src/main.py [--config FILE] [--state FILE]``.
"""

import argparse
import logging
import sys

import globalvar
import persistence
from display_manager import DisplayManager
from input_manager import InputError, InputManager
from order_model import ORDER_PENDING
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Shortcuts: a=start s=status o=orders "
    "r=riders m=map t=tick w=save l=load h=help q=quit"
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant, then customer) and show route
  status (s)           System funds, riders and their orders
  orders (o)           All order details
  riders (r)           Status-change history of every rider
  map (m)              ASCII map with riders and active orders
  tick [n] (t)         Advance simulated time by n ticks (default 1)
  save [file] (w)      Save state to JSON (default dispatch_state.json)
  load [file] (l)      Load state from JSON
  history              Show command history
  help (h, ?)          Show this help
  quit / exit (q)      Leave the program
  !!                   Repeat the previous command
Coordinates range 0-1000; orders are placed on the 100-unit grid cell corners."""

DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000


class DispatchShell:
    """Dispatches parsed commands to the system components."""

    def __init__(self, system, display, inputs):
        """Create the command shell.

        Args:
            system (SystemManager): System manager.
            display (DisplayManager): Display helper.
            inputs (InputManager): Input helper.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the interactive loop until quit or end of input."""
        print(BANNER)
        while self.system.is_running():
            try:
                parsed = self.inputs.read_command()
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if parsed is None:
                continue
            name, args = parsed
            try:
                self.handlers[name](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Command '%s' failed", name)
                print(f"Error while running '{name}': {exc}")
                for issue in self.system.check_consistency():
                    print(f"  recovered: {issue}")
        print("Goodbye.")

    # ----- helpers ---------------------------------------------------------
    def _markers_for_orders(self, orders):
        """Build map markers for restaurants, customers and riders."""
        markers = []
        for rider in self.system.riders:
            markers.append((rider.x, rider.y, "R"))
        for order in orders:
            markers.append((order.res_pos[0], order.res_pos[1], "S"))
            markers.append((order.cus_pos[0], order.cus_pos[1], "C"))
        return markers

    # ----- commands --------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, recruit if needed, and show the assigned route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])

        order, new_rider = self.system.submit_order(res_pos, cus_pos)
        print(f"Restaurant grid coordinates: {order.res_pos}")
        print(f"Customer grid coordinates:   {order.cus_pos}")
        if new_rider is not None:
            print(f"New rider added: #{new_rider.rider_id} "
                  f"(funds now {self.system.funds})")
        else:
            print("New rider added: no")

        if order.status == ORDER_PENDING or order.rider_id is None:
            print("No rider available (insufficient funds or no riders). "
                  "Order %d remains pending." % order.id)
            return

        rider = self.system.find_rider(order.rider_id)
        route = PathPlanner.plan_full_route(rider.position, order.res_pos,
                                            order.cus_pos)
        length = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(length, rider.speed)
        print(f"Order {order.id} assigned to rider #{rider.rider_id} "
              f"(status: {STATE_NAMES.get(rider.state)})")
        print(f"Rider speed: {rider.speed} units/tick | route length: "
              f"{length} units | estimated time: {ticks} ticks")
        print("Route map:")
        print(self.display.render_map(route=route,
                                      markers=self._markers_for_orders([order])))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        pending = len(self.system.pending_orders)
        print(self.display.render_status(self.system.funds,
                                         self.system.riders,
                                         self.system.current_tick,
                                         pending))

    def cmd_orders(self, args):
        """Print the details of every order."""
        print(self.display.render_orders(
            self.system.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change history for every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.system.order_manager.all_orders()
                  if o.status != "completed"]
        print(self.display.render_map(markers=self._markers_for_orders(active)))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise InputError(f"tick count must be 1-{MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        busy = sum(1 for r in self.system.riders if r.active_orders())
        print(f"Advanced {count} tick(s). Now at tick {self.system.current_tick}; "
              f"{busy} rider(s) busy.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        persistence.save_state(path)
        print(f"State saved to {path}")

    def cmd_load(self, args):
        """Load the system state from a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            persistence.load_state(path)
        except (OSError, ValueError) as exc:
            raise InputError(f"could not load '{path}': {exc}") from None
        print(f"State loaded from {path}")

    def cmd_history(self, args):
        """Print the command history of this session."""
        if not self.inputs.history:
            print("No commands in history.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()


def build_arg_parser():
    """Create the command-line argument parser.

    Returns:
        argparse.ArgumentParser: Configured parser.
    """
    parser = argparse.ArgumentParser(description=BANNER.splitlines()[0])
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--state", help="JSON state file to load at startup")
    parser.add_argument("--log-level", default="WARNING",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    return parser


def main(argv=None):
    """Program entry point.

    Args:
        argv (list[str] | None): Command-line arguments (defaults to
            ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    init_system()
    system = SystemManager()
    try:
        if args.config:
            system.apply_params(persistence.load_config(args.config))
            print(f"Configuration loaded from {args.config}")
        if args.state:
            persistence.load_state(args.state)
            print(f"State loaded from {args.state}")
    except (OSError, ValueError) as exc:
        print(f"Startup error: {exc}", file=sys.stderr)
        return 1

    shell = DispatchShell(system, DisplayManager(), InputManager())
    shell.run()
    logger.debug("Final funds: %s", globalvar.get_value("funds"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
