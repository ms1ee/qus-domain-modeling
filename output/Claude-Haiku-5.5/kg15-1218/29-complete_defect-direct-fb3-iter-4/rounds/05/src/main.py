"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` from the project root. The main loop reads
one command per iteration; each ``tick`` advances the simulated clock by one
unit of time.
"""

import logging
import os
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order_model import ACTIVE_STATUSES
from system import init_system, SystemManager

logger = logging.getLogger("dispatch")
MAX_TICKS_PER_COMMAND = 10000


def configure_logging():
    """Configure logging from the ``DISPATCH_LOG_LEVEL`` environment variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


class DispatchApp:
    """Ties together the system manager, display and input handling."""

    def __init__(self):
        """Create the application using the initialised global state."""
        self.manager = SystemManager.get_instance()
        self.display = DisplayManager()
        self.inp = InputManager()
        self.handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the main command loop until the user quits."""
        print(self.display.render_banner())
        while globalvar.get_value("running", False):
            try:
                raw = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                line = self.inp.expand(raw)
                command, args = self.inp.parse(line)
                if command is None:
                    continue
                self.inp.record(line)
                self.handlers[command](args)
            except (ValueError, TypeError) as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # error recovery path
                logger.exception("unexpected error handling %r", raw)
                print(f"Unexpected internal error: {exc}. Recovering state...")
                for problem in self.manager.check_consistency():
                    print(f"  - {problem}")
        print("Goodbye.")

    def _cmd_start(self, args):
        """Place an order, simulate it to completion and show the route."""
        coords = self.inp.read_coordinates(args)
        result = self.manager.submit_order(coords)
        order = result["order"]
        rider = result["rider"]
        print(self.display.render_order_placed(order, rider,
                                               result["new_rider"]))
        if rider is None:
            print("The order is queued and will be dispatched automatically "
                  "once a rider is available (use 'tick' to advance time).")
            return
        elapsed = self.manager.run_until_order_complete(order)
        print(self.display.render_order_result(order, rider, elapsed))
        print("Route map:")
        print(self.display.render_map(self.manager.riders, [order]))

    def _cmd_status(self, _args):
        """Show funds, tick, riders and their order lists."""
        print(self.display.render_status(
            self.manager.funds, self.manager.riders,
            len(self.manager.orders.pending_orders()), self.manager.tick_count))

    def _cmd_orders(self, _args):
        """Show the table of all orders."""
        print(self.display.render_orders(self.manager.orders.all_orders()))

    def _cmd_riders(self, _args):
        """Show every rider's recorded status changes."""
        print(self.display.render_riders(self.manager.riders))

    def _cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.manager.riders,
                                      self.manager.active_orders()))

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count must be an integer, got '{args[0]}'")
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            completed = self.manager.tick()
            if completed:
                print(self.display.render_tick_report(
                    self.manager.tick_count, completed))
        if count > 1 and not completed:
            print(f"Now at tick {self.manager.tick_count}.")

    def _cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else "state.json"
        self.manager.save_state(path)
        print(f"State saved to {path}.")

    def _cmd_history(self, _args):
        """Print previously entered commands."""
        if not self.inp.history:
            print("No commands in history.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"  {index:>3}  {line}")

    def _cmd_help(self, _args):
        """Print the command reference."""
        print(self.display.render_help())

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main():
    """Program entry point.

    Returns:
        Process exit code.
    """
    configure_logging()
    init_system()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
