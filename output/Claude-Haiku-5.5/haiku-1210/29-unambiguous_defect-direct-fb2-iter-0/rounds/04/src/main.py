"""Interactive command-line front end for the food delivery dispatch simulator.

Run with:  python src/main.py [--config FILE] [--log-file FILE] [--no-history]
"""

import argparse
import atexit
import logging
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import init_system

DEFAULT_CONFIG_PATH = "dispatch_config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"
HISTORY_PATH = os.path.join(os.path.expanduser("~"), ".food_dispatch_history")
MAX_TICKS_PER_COMMAND = 10000

logger = logging.getLogger("dispatch")


def setup_logging(log_file):
    """Configure file logging at INFO level for debugging."""
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _write_history(readline_module, path):
    """Persist readline history, ignoring I/O errors."""
    try:
        readline_module.write_history_file(path)
    except OSError:
        pass


def setup_history(path):
    """Enable command-line history (arrow keys) when readline is available.

    Returns:
        True if history support was enabled.
    """
    try:
        import readline
    except ImportError:
        return False
    try:
        readline.read_history_file(path)
    except OSError:
        pass
    readline.set_history_length(500)
    atexit.register(_write_history, readline, path)
    return True


class Dispatcher:
    """Maps user commands onto system operations and prints results."""

    def __init__(self, system, input_manager=None, out=print,
                 input_func=input):
        """Create the dispatcher.

        Args:
            system: SystemManager instance.
            input_manager: Optional InputManager (created when omitted).
            out: Callable used for output.
            input_func: Callable used for reading input.
        """
        self.system = system
        self.inputs = input_manager or InputManager()
        self.display = DisplayManager()
        self.out = out
        self.input_func = input_func
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line: Raw user input.

        Raises:
            InputError: On unknown commands or invalid arguments.
        """
        command, args = self.inputs.parse_command(line)
        if command is None:
            return
        self.commands[command](args)

    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, assign a rider and show the route with ETA."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            self.out("Enter restaurant_x restaurant_y customer_x customer_y "
                     "(integers 0-800):")
            coords = self.inputs.prompt_coordinates(self.input_func)

        order = self.system.order_manager.create_order(*coords)
        rider, added = self.system.dispatch_order(order)

        self.out(f"Order #{order.id} created.")
        self.out(f"  Restaurant grid point: {order.res_pos} "
                 f"(input {coords[0]}, {coords[1]})")
        self.out(f"  Customer grid point:   {order.cus_pos} "
                 f"(input {coords[2]}, {coords[3]})")
        if rider is None:
            self.out("No rider could be assigned (funds insufficient for "
                     "recruitment). The order stays pending and is retried "
                     "every tick.")
            return

        self.out(f"New rider added: {'yes' if added else 'no'}")
        self.out(f"Assigned to rider #{rider.rider_id} at "
                 f"({rider.x}, {rider.y}), speed {rider.speed} units/tick, "
                 f"state: {STATE_NAMES[rider.state]}")
        waypoints = PathPlanner.plan_full(rider.x, rider.y,
                                          *order.res_pos, *order.cus_pos)
        length = PathPlanner.route_length((rider.x, rider.y), waypoints)
        eta = PathPlanner.estimate_ticks(length, rider.speed)
        self.out(f"Route length: {length} units; estimated time: {eta} "
                 f"tick(s) (queued orders of this rider not included).")
        polyline = DisplayManager.expand_polyline((rider.x, rider.y),
                                                  waypoints)
        self.out(DisplayManager.render_map(riders=[rider], orders=[order],
                                           route=polyline))

    def cmd_status(self, args):
        """Show funds, every rider's state and the current map."""
        system = self.system
        self.out(DisplayManager.render_status(system.funds,
                                              system.current_tick,
                                              system.riders))
        self.out(DisplayManager.render_map(
            riders=system.riders,
            orders=system.order_manager.active_orders()))

    def cmd_orders(self, args):
        """List details of all orders."""
        self.out(DisplayManager.render_orders(
            self.system.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Show the status-change log of every rider."""
        self.out(DisplayManager.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Show the map with riders and active orders."""
        self.out(DisplayManager.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance simulated time by one or more ticks."""
        steps = 1
        if args:
            steps = self.inputs.parse_positive_int(args[0], 1,
                                                   MAX_TICKS_PER_COMMAND)
        for _ in range(steps):
            self.system.tick()
        self.out(f"Advanced {steps} tick(s). Current tick: "
                 f"{self.system.current_tick}. Funds: {self.system.funds}. "
                 f"Active orders: {len(self.system.order_manager.active_orders())}.")

    def cmd_run(self, args):
        """Advance time until every order is completed."""
        ran = self.system.run_until_idle(MAX_TICKS_PER_COMMAND)
        remaining = len(self.system.order_manager.active_orders())
        if remaining:
            self.out(f"Stopped after {ran} tick(s); {remaining} order(s) "
                     f"still active.")
        else:
            self.out(f"All orders completed after {ran} tick(s). "
                     f"Funds: {self.system.funds}.")

    def cmd_save(self, args):
        """Save the simulation state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not save state: {exc}") from None
        self.out(f"State saved to {path}.")

    def cmd_help(self, args):
        """Print the command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the program."""
        self.system.shutdown()
        self.out("Goodbye.")


def run_repl(dispatcher, input_func=input, out=print):
    """Run the main command loop until quit, EOF or interrupt.

    Each iteration reads one command; errors are reported and the loop
    continues, preserving system state.

    Args:
        dispatcher: Dispatcher instance.
        input_func: Callable used to read lines.
        out: Callable used to print output.
    """
    out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
    while globalvar.get_value("running", False):
        try:
            line = input_func("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            break
        try:
            dispatcher.execute(line)
        except InputError as exc:
            out(f"Input error: {exc}")
        except Exception as exc:  # noqa: BLE001 - recover and continue
            logger.exception("command failed: %r", line)
            out(f"Error: {exc}. System state preserved; please try again.")


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH,
                        help="JSON configuration file (optional).")
    parser.add_argument("--log-file", default=None,
                        help="Log file path (overrides config).")
    parser.add_argument("--no-history", action="store_true",
                        help="Disable persistent command history.")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    try:
        system = init_system(args.config)
    except (OSError, ValueError) as exc:
        print(f"Warning: could not load configuration ({exc}); "
              f"using defaults.")
        system = init_system(None)

    setup_logging(args.log_file or system.config["log_file"])
    if not args.no_history:
        setup_history(HISTORY_PATH)

    dispatcher = Dispatcher(system)
    run_repl(dispatcher)
    return 0


if __name__ == "__main__":
    sys.exit(main())
