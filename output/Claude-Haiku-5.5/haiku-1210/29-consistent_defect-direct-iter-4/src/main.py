"""Entry point: command-line food delivery dispatch simulator.

Each iteration of the main loop is one unit of simulated time (a tick):
the user command is processed, then all riders advance by one tick.
"""

import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from order_model import ORDER_PENDING
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Enter an order: restaurant then customer coordinates (0-1000).
  status               [st] System funds, riders, their state and order lists.
  orders               [o]  Details of all orders.
  riders               [r]  Full status-change log of every rider.
  map                  [m]  ASCII map of riders and active orders.
  tick [n]             [t]  Advance time by n ticks (default 1).
  save [file]               Save state to JSON (default dispatch_state.json).
  load [file]               Load state from JSON.
  history              [hist] Show previously entered commands.
  help                 [h]  Show this help.
  quit / exit          [q]  Exit the program.
Press Up/Down to recall previous commands when readline is available."""


class DispatchApp:
    """Wires together the system, order manager, display and input handling."""

    def __init__(self):
        """Initialise all managers and the command table."""
        self.system = init_system()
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
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # --------------------------------------------------------------- loop
    def run(self):
        """Run the main simulation loop until the user quits."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line("dispatch> ")
                self.execute(line)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Exiting.")
                break
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery
                logger.exception("unexpected error")
                print(f"Unexpected error: {exc}. Attempting state recovery...")
                fixes = self.system.repair()
                print(f"Recovered {fixes} inconsistencies.")
            if self.system.running:
                self.system.tick()
        print("Goodbye.")

    def execute(self, line):
        """Parse and run one command line."""
        command, args = self.inp.parse(line)
        if command is None:
            return
        logger.info("command %s args=%s", command, args)
        self._handlers[command](args)

    # ------------------------------------------------------------ commands
    def cmd_start(self, args):
        """Create an order, dispatch it and display the route."""
        rest_x, rest_y, cust_x, cust_y = self.inp.read_order_coordinates(args)
        riders_before = len(self.system.riders)
        order = self.orders.create_order([rest_x, rest_y], [cust_x, cust_y])
        self.orders.submit(order)
        self.system.dispatch(self.orders)
        if order.status == ORDER_PENDING:
            print("No rider could be assigned; the order remains pending.")
            return
        rider = self.system.get_rider(order.rider_id)
        added = len(self.system.riders) > riders_before
        trace = self.system.run_until_order(order)
        print(self.display.format_start_summary(order, rider, added, trace))
        print(self.display.render_map(self.system.riders, [order], trace,
                                      include_completed=True))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        issues = self.system.check_consistency()
        print(self.display.format_status(self.system.funds, self.system.riders, issues))

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, _args):
        """Print the rider event log."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, _args):
        """Print the map with riders and active orders."""
        active = [o for o in self.orders.all_orders()
                  if o.status != "completed"]
        print(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError("tick count must be an integer") from None
            if not 1 <= count <= 1000:
                raise InputError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s); current tick {self.system.current_tick}.")

    def cmd_save(self, args):
        """Save state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_load(self, args):
        """Load state from a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            self.system.load_state(path)
        except (OSError, ValueError, KeyError) as exc:
            print(f"Could not load state: {exc}")
            return
        print(f"State loaded from {path}.")

    def cmd_history(self, _args):
        """Print previously entered commands."""
        if not self.inp.history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.shutdown()


def main():
    """Configure logging and start the interactive simulator."""
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = DispatchApp()
    except Exception as exc:  # startup failure
        print(f"Failed to start system: {exc}", file=sys.stderr)
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
