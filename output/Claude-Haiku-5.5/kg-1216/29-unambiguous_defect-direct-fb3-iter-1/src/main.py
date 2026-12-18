"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config FILE] [--debug] [--log-file FILE]
"""

import argparse
import logging
import sys

import globalvar
import persistence
import settings
import system
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Map is 8x8 cells of 100 units each."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [n] Create an order (restaurant then customer, 0-800).
                           Shows grid points, new-rider flag, route map, speed, ETA.
  status               [s] System funds, riders, states and order lists.
  orders               [o] Details of every order.
  riders               [r] Status-change history of every rider.
  map                  [m] ASCII city map with riders and active orders.
  tick [n]             [t] Advance the simulation by n ticks (default 1).
  check                [c] Consistency check, with automatic recovery.
  save [file]          [v] Save configuration and state as JSON.
  history                  Show command history.
  help                 [h] Show this help.
  quit / exit          [q] Leave the program.
Shortcuts: !! repeats the last command, !n repeats history entry n."""


class Application:
    """Wires the managers together and runs the command loop."""

    def __init__(self, input_manager=None):
        """Create the application.

        Args:
            input_manager: optional InputManager (defaults to a stdin-based one).
        """
        self.inp = input_manager or InputManager()
        self.display = DisplayManager()
        self.system = None
        self.orders = None
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def start(self):
        """Initialize the system state and managers."""
        self.system = system.init_system()
        self.orders = OrderManager(self.system)
        logger.info("Application started")

    def run(self):
        """Run the main loop until quit, end of input or interrupt.

        Returns:
            int: process exit code.
        """
        print(BANNER)
        while self.system.running:
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except InputError as exc:
                print("Input error: %s" % exc)
            except Exception as exc:  # keep the simulator alive on unexpected failures
                logger.exception("Command failed: %s", line)
                print("Error: %s. Running consistency recovery." % exc)
                self.check_and_recover(quiet=True)
        print("Goodbye.")
        return 0

    def execute(self, line):
        """Parse and dispatch one command line.

        Args:
            line: raw user input.

        Raises:
            InputError: for unknown commands or invalid arguments.
        """
        command, args = self.inp.parse(line)
        handler = self.handlers.get(command)
        if handler is None:
            raise InputError("unknown command '%s'. Type 'help' for a list." % command)
        handler(args)

    def check_and_recover(self, quiet=False):
        """Run consistency checks and repair what can be repaired.

        Args:
            quiet: when True, print nothing unless problems were found.

        Returns:
            tuple[list[str], list[str]]: issues found and repairs performed.
        """
        issues = self.system.check_consistency()
        actions = self.system.recover() if issues else []
        if issues and not quiet:
            print("Consistency issues found:")
            for issue in issues:
                print("  - %s" % issue)
            for action in actions:
                print("  * repaired: %s" % action)
        return issues, actions

    def cmd_start(self, args):
        """Handle ``start``: create and assign an order.

        Args:
            args: optional four coordinate tokens. Without them the user is prompted.
        """
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            coords = self.inp.prompt_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        try:
            result = self.orders.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        except RuntimeError as exc:
            print("Order rejected: %s" % exc)
            return
        print(self.display.order_result_report(result))
        print(self.display.render_map(route=result["route"], route_start=result["route_start"]))

    def cmd_status(self, args):
        """Handle ``status``: print the system snapshot."""
        print(self.display.status_report())

    def cmd_orders(self, args):
        """Handle ``orders``: print all order details."""
        print(self.display.orders_report())

    def cmd_riders(self, args):
        """Handle ``riders``: print every rider's event history."""
        print(self.display.riders_report())

    def cmd_map(self, args):
        """Handle ``map``: print the ASCII city map."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation clock.

        Args:
            args: optional tick count.
        """
        count = self.inp.parse_count(args, default=1)
        self.system.tick(count)
        busy = len(self.system.riders) - len(self.system.idle_riders())
        print("Advanced %d tick(s). Now at tick %d. Busy riders: %d/%d."
              % (count, self.system.tick_count, busy, len(self.system.riders)))
        self.check_and_recover(quiet=True)

    def cmd_check(self, args):
        """Handle ``check``: run consistency checks and recovery."""
        issues, actions = self.check_and_recover(quiet=True)
        if not issues:
            print("System state is consistent.")
            return
        print("Consistency issues found:")
        for issue in issues:
            print("  - %s" % issue)
        for action in actions:
            print("  * repaired: %s" % action)

    def cmd_save(self, args):
        """Handle ``save [file]``: export configuration and state as JSON.

        Args:
            args: optional destination path.
        """
        path = persistence.save_state(args[0] if args else None)
        print("State saved to %s" % path)

    def cmd_history(self, args):
        """Handle ``history``: list previously entered commands."""
        if not self.inp.history:
            print("No history yet.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print("  %3d  %s" % (index, entry))

    def cmd_help(self, args):
        """Handle ``help``: print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle ``quit``/``exit``: stop the main loop."""
        self.system.stop()


def build_parser():
    """Create the command-line argument parser.

    Returns:
        argparse.ArgumentParser
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=settings.CONFIG_FILE,
                        help="JSON configuration file (default: %(default)s)")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", default=None, help="also write logs to this file")
    return parser


def configure_logging(debug, log_file=None):
    """Configure root logging to stderr and optionally a log file.

    Args:
        debug: enable DEBUG level when True, otherwise WARNING.
        log_file: optional path for a log file.
    """
    handlers = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: optional argument list (defaults to sys.argv[1:]).

    Returns:
        int: exit status.
    """
    args = build_parser().parse_args(argv)
    configure_logging(args.debug, args.log_file)
    try:
        applied = settings.load_settings(args.config)
        if applied:
            print("Loaded configuration: %s" % ", ".join(sorted(applied)))
    except ValueError as exc:
        print("Configuration error: %s" % exc)
        return 1

    app = Application()
    app.start()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
