"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--debug]

The simulation clock advances only through the ``step`` and ``run``
commands. Each tick of the simulation loop calls ``move()`` on every rider.
"""

import logging
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system
import globalvar

logger = logging.getLogger("dispatch")

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]   [s] Submit an order (restaurant then customer, 0-800)
  status                [t] Funds, tick, riders and consistency check
  orders                [o] Table of all orders
  riders                [r] Status-change log for every rider
  map                   [m] ASCII map of riders and active orders
  step [n]              [n] Advance the simulation by n tick(s) (default 1)
  run                   [u] Advance until all queued orders are delivered
  save [path]           [v] Save state to JSON
  load [path]           [l] Load state from JSON
  history               [y] Show command history (use !n to repeat entry n)
  help                  [h] Show this help
  quit / exit           [q] Leave the program
"""


def setup_logging(debug=False):
    """Configure logging to the data log file, falling back to stderr."""
    level = logging.DEBUG if debug else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        config.ensure_data_dir()
        logging.basicConfig(filename=config.LOG_FILE, level=level,
                            format=fmt, encoding="utf-8")
    except OSError:
        logging.basicConfig(level=level, format=fmt, stream=sys.stderr)


class DispatchApp:
    """Interactive application wiring together all system modules."""

    def __init__(self):
        """Initialise the system and create the collaborating managers."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until the system stops."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                self.cmd_quit([])
                break
            if not line:
                continue
            try:
                self.handle(line)
            except Exception as exc:  # keep the simulation alive
                logger.exception("Unexpected error handling %r", line)
                print(f"Unexpected error: {exc}. State preserved; "
                      "details were written to the log.")
        print("Goodbye.")

    def handle(self, line):
        """Parse and execute one command line."""
        try:
            name, args = self.inputs.parse_command(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        if not name:
            return
        handler = self.handlers.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for a list.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Submit an order and show the assigned rider's route."""
        try:
            if args:
                values = self.inputs.parse_coordinates(args)
            else:
                text = input("restaurant_x restaurant_y customer_x "
                             "customer_y: ")
                values = self.inputs.parse_coordinates(text)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return

        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        try:
            order, rider, new_rider = self.orders.submit_order(
                restaurant, customer)
        except (ValueError, LookupError, RuntimeError) as exc:
            print(f"Could not place order: {exc}")
            return

        print(f"Order #{order.id} accepted.")
        print(f"Restaurant: input {order.raw_restaurant} -> grid "
              f"{order.res_pos}")
        print(f"Customer:   input {order.raw_customer} -> grid "
              f"{order.cus_pos}")
        print(f"Distance: {order.distance} units")
        if new_rider:
            print(f"A new rider was recruited: Rider {rider.rider_id}.")
        else:
            print("No new rider was needed.")
        print(f"Assigned to Rider {rider.rider_id} "
              f"(state: {rider.state_name}, queued orders: "
              f"{len(rider.orders)}).")

        route = self.orders.build_route(rider)
        print(self.display.render_map(self.system.riders,
                                      self.orders.active_orders(), route))
        print(self.display.legend())
        print(self.display.render_route_summary(rider, route))

    def cmd_status(self, args):
        """Show funds, tick, rider details and consistency results."""
        issues = self.system.check_consistency()
        print(self.display.render_status(
            self.system.funds, self.system.tick_count, self.system.riders,
            config.get_setting("max_riders"), issues))

    def cmd_orders(self, args):
        """Show the table of all orders."""
        print(self.display.render_orders(globalvar.get_value("orders") or []))

    def cmd_riders(self, args):
        """Show every recorded status change for all riders."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the current map with riders and active orders."""
        print(self.display.render_map(self.system.riders,
                                      self.orders.active_orders()))
        print(self.display.legend())

    def cmd_step(self, args):
        """Advance the simulation by one or more ticks."""
        try:
            count = self.inputs.parse_positive_int(
                args, 1, config.get_setting("max_run_ticks"))
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.tick_count}.")

    def cmd_run(self, args):
        """Advance the simulation until all queued orders are delivered."""
        executed = self.system.run_until_idle(
            config.get_setting("max_run_ticks"))
        pending = sum(len(r.orders) for r in self.system.riders)
        print(f"Ran {executed} tick(s). Current tick: "
              f"{self.system.tick_count}. Pending orders: {pending}.")

    def cmd_save(self, args):
        """Persist the simulation state to a JSON file."""
        path = args[0] if args else config.STATE_FILE
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_load(self, args):
        """Restore the simulation state from a JSON file."""
        path = args[0] if args else config.STATE_FILE
        if self.system.load_state(path):
            print(f"State loaded from {path}.")
        else:
            print(f"Could not load state from {path}.")

    def cmd_history(self, args):
        """List remembered commands."""
        if not self.inputs.history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        logger.info("Simulation stopped by user")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    argv = sys.argv[1:] if argv is None else argv
    setup_logging(debug="--debug" in argv)
    try:
        app = DispatchApp()
    except Exception as exc:  # pragma: no cover - startup failure
        logger.exception("Startup failed")
        print(f"Startup failed: {exc}")
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
