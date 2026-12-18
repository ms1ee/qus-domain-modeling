"""Command-line entry point of the food delivery dispatch simulator.

The main loop runs one iteration per user command. Simulated time advances
by one tick per iteration of the ``tick`` command (``tick N`` runs N ticks).
Errors are reported to the user and the system state is checked and repaired
after every command so that the program keeps running.
"""

import argparse
import logging
import sys

import globalvar
from config import DEFAULT_CONFIG_FILE, DEFAULT_STATE_FILE
from display import DisplayManager
from input_manager import InputManager
from order import NoRiderAvailableError, OrderManager
from order_model import ORDER_COMPLETED
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (a)  Submit an order: restaurant then customer grid coords 0-800.
  status               (s)  Funds, riders, their positions, states and orders.
  orders               (o)  Details of all orders.
  riders               (r)  Status-change log of every rider.
  map                  (m)  ASCII map of riders, restaurants, customers and streets.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [file]          (w)  Save state as JSON (default dispatch_state.json).
  history              (hist) Show previously entered commands.
  help                 (h)  Show this help.
  quit                 (q)  Exit the program (also: exit, x)."""


class Application:
    """Main application: owns the subsystems and dispatches user commands."""

    def __init__(self, config_path=None):
        """Initialise the system and the user-facing managers.

        Args:
            config_path: Optional JSON configuration file path.
        """
        self.system = init_system(config_path)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.commands = {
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
        """Run the interactive loop until the system stops or input ends."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.execute(line)
            except Exception:  # Error recovery: keep the program alive.
                logger.exception("unexpected error while executing %r", line)
                print("An unexpected error occurred; the system state was checked.")
                self.system.check_consistency()

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line: Raw user input.
        """
        command, args = self.inputs.parse(line)
        if command is None:
            return
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command {command!r}. Type 'help' for the list of commands.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Handle ``start``: submit an order and show the assigned route."""
        if not args:
            print("Enter: restaurant_x restaurant_y customer_x customer_y (integers 0-800)")
            args = self.inputs.read_line("start> ").split()
        try:
            restaurant, customer = self.inputs.parse_coordinates(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        try:
            result = self.orders.submit(restaurant, customer)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        except NoRiderAvailableError as exc:
            print(f"Cannot assign order: {exc}")
            return
        print(self.display.format_order_result(result, globalvar.get_value("riders")))

    def cmd_status(self, args):
        """Handle ``status``: print the system snapshot."""
        print(self.display.status_text(self.system, self.system.riders()))

    def cmd_orders(self, args):
        """Handle ``orders``: print the order table."""
        print(self.display.orders_text(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Handle ``riders``: print every rider's status-change log."""
        print(self.display.riders_text(self.system.riders()))

    def cmd_map(self, args):
        """Handle ``map``: print the ASCII map."""
        print(self.display.render_map(self.system.riders(), self.orders.active_orders()))

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                print(f"Input error: tick count must be an integer, got {args[0]!r}")
                return
        if not 1 <= steps <= 1000:
            print("Input error: tick count must be between 1 and 1000")
            return

        def completed_count():
            return sum(
                1
                for o in (globalvar.get_value("orders") or [])
                if o.status == ORDER_COMPLETED
            )

        before = completed_count()
        for _ in range(steps):
            self.system.tick()
        after = completed_count()
        print(
            f"Advanced {steps} tick(s). Now at t={self.system.time}. "
            f"Orders completed in this run: {after - before}."
        )

    def cmd_save(self, args):
        """Handle ``save [file]``: write the state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save state to {path}: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Handle ``history``: list previously entered commands."""
        if not self.inputs.history:
            print("No command history yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args):
        """Handle ``help``: print the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle ``quit``: stop the main loop."""
        self.system.running = False
        print("Goodbye.")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed ``argparse.Namespace``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG_FILE,
        help="JSON configuration file (optional)",
    )
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", default=None, help="write logs to this file")
    return parser.parse_args(argv)


def configure_logging(debug=False, log_file=None):
    """Configure the root logger for console and optional file output.

    Args:
        debug: Use DEBUG level when True, WARNING otherwise.
        log_file: Optional file path for log output.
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
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(debug=args.debug, log_file=args.log_file)
    app = Application(config_path=args.config)
    try:
        app.run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
