"""Entry point of the Food Delivery Order Dispatch System simulator.

Run from the project root with:
    python src/main.py [--config config.json] [--debug] [--log-file dispatch.log]

Each command entered is executed in one iteration of the main loop. Simulated
time advances only through the 'tick' command, where every tick moves all
riders, recruits riders when required and assigns pending orders.
"""

import argparse
import logging
import sys

from config import load_config
from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import HELP_TEXT, InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_IDLE  # noqa: F401
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = "Food Delivery Order Dispatch System - type 'help' for commands."
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000


class DispatchApp:
    """Interactive command-line application controlling the simulation."""

    def __init__(self):
        """Create the managers and register command handlers."""
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inp = InputManager()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the user quits or input ends."""
        print(BANNER)
        while get_value("running"):
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                set_value("running", False)
                break
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected error while executing %r", line)
                print(f"Unexpected error: {exc}. Recovering system state...")
                self.system.repair_state(self.orders)
                print("Recovery complete.")
        print("Goodbye.")

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line: Raw user input.
        """
        command, args = self.inp.parse(line)
        if command is None:
            return
        self._handlers[command](args)

    def cmd_start(self, args):
        """Create an order, recruit if needed, assign it and show the route.

        Args:
            args: Optional four coordinate tokens; prompts if omitted.
        """
        if args and len(args) != 4:
            raise InputError("start expects four integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        coords = self.inp.parse_coordinates(args) if args else self.inp.prompt_coordinates()

        order = self.orders.create_order(coords)
        new_rider = self.system.maybe_recruit(self.orders.pending_count())
        self.orders.assign_pending()

        print(f"Order #{order.id} created.")
        print(f"Restaurant grid point: ({order.res_pos[0]}, {order.res_pos[1]})")
        print(f"Customer grid point:   ({order.cus_pos[0]}, {order.cus_pos[1]})")
        if new_rider is not None:
            print(f"New rider added: R{new_rider.rider_id} "
                  f"(cost {CONFIG_COST()}, funds now {self.system.funds()})")
        else:
            print("New rider added: no")

        rider = self.system.find_rider(order.rider_id) if order.rider_id is not None else None
        if rider is None:
            print(f"Order #{order.id} is pending: no rider available. "
                  f"System funds: {self.system.funds()}")
            return

        print(f"Order #{order.id} assigned to R{rider.rider_id} "
              f"(current status: {rider.state_name()})")
        route = PathPlanner.route(rider.position(), order.res_pos)
        route += PathPlanner.route(order.res_pos, order.cus_pos)[1:]
        print(self.display.render_route_summary(rider, order.res_pos, order.cus_pos))
        print(self.display.render_map(get_value("riders"), self.orders.active_orders(), route))

    def cmd_status(self, args):
        """Show funds, time, and the status of every rider.

        Args:
            args: Unused; must be empty.
        """
        self._expect_no_args(args, "status")
        print(self.display.render_status(self.system.funds(), get_value("time"),
                                         get_value("riders")))

    def cmd_orders(self, args):
        """Show the details of all orders.

        Args:
            args: Unused; must be empty.
        """
        self._expect_no_args(args, "orders")
        print(self.display.render_orders(get_value("orders")))

    def cmd_riders(self, args):
        """Show every recorded status change for all riders.

        Args:
            args: Unused; must be empty.
        """
        self._expect_no_args(args, "riders")
        print(self.display.render_rider_log(get_value("riders")))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active order locations.

        Args:
            args: Unused; must be empty.
        """
        self._expect_no_args(args, "map")
        print(self.display.render_map(get_value("riders"), self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional single integer count of ticks.
        """
        steps = 1
        if args:
            if len(args) != 1:
                raise InputError("usage: tick [n]")
            steps = self.inp.parse_positive_int(args[0], "n", MAX_TICKS_PER_COMMAND)
        for _ in range(steps):
            self.system.tick(self.orders)
        completed = sum(1 for order in get_value("orders") if order.status == "completed")
        print(f"Advanced {steps} tick(s). Time is now {get_value('time')}. "
              f"Completed orders: {completed}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file.

        Args:
            args: Optional output file path.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not save state to '{path}': {exc}") from exc
        print(f"System state saved to {path}.")

    def cmd_help(self, args):
        """Print the command help.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Unused.
        """
        set_value("running", False)

    @staticmethod
    def _expect_no_args(args, name):
        """Raise InputError if a command that takes no arguments received some."""
        if args:
            raise InputError(f"'{name}' takes no arguments")


def CONFIG_COST():
    """Return the configured recruitment cost for display purposes."""
    from config import CONFIG
    return CONFIG["recruit_cost"]


def parse_arguments(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional list of arguments (defaults to sys.argv).

    Returns:
        The parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameter overrides")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="file receiving log output")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def setup_logging(log_file, debug):
    """Configure logging to a file.

    Args:
        log_file: Path of the log file.
        debug: If True, log at DEBUG level; otherwise INFO.
    """
    logging.basicConfig(
        filename=log_file,
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    args = parse_arguments(argv)
    setup_logging(args.log_file, args.debug)
    try:
        load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"Warning: configuration not loaded ({exc}). Using defaults.")
        logger.warning("Configuration not loaded: %s", exc)
    init_system()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
