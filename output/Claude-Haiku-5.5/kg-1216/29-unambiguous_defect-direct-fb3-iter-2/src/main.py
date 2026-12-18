"""Entry point: command-line food delivery dispatch simulator.

Run with:  python src/main.py [--debug] [--load FILE]

Each iteration of the main loop processes one user command and then
advances the simulation by one tick.
"""

import argparse
import logging
import math
import sys

import config
import globalvar
import persistence
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (n) Create an order; restaurant then customer (0-800)
  status               (s) Funds, time, and every rider's status and orders
  orders               (o) Details for all orders
  riders               (r) Event log of every rider status change
  map                  (m) ASCII map of riders and active orders
  tick [n]             (t) Advance the simulation by n extra ticks
  save [file]              Save state to JSON
  load [file]              Load state from JSON
  history                  Show command history
  help                 (h) Show this help
  quit / exit          (q/x) Leave the program
History: !! repeats the last command, !n repeats entry n."""


class DispatchApp:
    """Connects the input, dispatch, simulation and display modules."""

    def __init__(self):
        """Initialise the system and all manager objects."""
        self.system = init_system()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the main loop: one command and one tick per iteration."""
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.execute(line)
            except (ValueError, TypeError, RuntimeError, CommandError) as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the program alive
                logger.exception("Unexpected error while handling command")
                print("Error: unexpected failure; state preserved, see log.")
            if self.system.is_running():
                try:
                    self.system.tick()
                except Exception:  # noqa: BLE001
                    logger.exception("Tick failed")
                    print("Error: simulation tick failed; see log.")
        print("Goodbye.")

    def execute(self, line):
        """Resolve and run one user command line.

        Args:
            line: Raw input text.
        """
        command, args = self.inputs.resolve(line)
        if command is None:
            return
        handler = self.handlers.get(command)
        if handler is None:
            raise CommandError(f"no handler for '{command}'")
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, assign it and show the route map.

        Args:
            args: Optional four coordinate tokens; prompted if absent.
        """
        coords = (self.inputs.parse_coordinates(args) if args
                  else self.inputs.prompt_coordinates())
        order = self.orders.create_order(coords)
        rider, new_rider = self.orders.dispatch(order)

        route = self.display.planned_route(rider.position(),
                                           order.res_pos, order.cus_pos)
        queued = len(rider.orders) - 1
        print(f"Order #{order.id} created at tick {order.created_at}.")
        print(f"  Restaurant grid position: {order.res_pos}")
        print(f"  Customer grid position:   {order.cus_pos}")
        if new_rider:
            print(f"  New rider added: Rider #{rider.rider_id} "
                  f"(cost {config.RECRUIT_COST}).")
        else:
            print("  New rider added: no (existing rider assigned).")
        print(f"  Assigned to Rider #{rider.rider_id}"
              + (f" (queued behind {queued} order(s))." if queued > 0 else "."))
        print("  " + self.display.render_route_summary(
            rider, route, rider.speed))
        print(self.display.render_map(self._riders(), [order], route))

    def cmd_status(self, _args):
        """Print the system status snapshot and consistency issues."""
        print(self.display.render_status(self.system.funds, self.system.time,
                                         self._riders()))
        problems = self.system.check_consistency()
        if problems:
            print("Consistency issues: " + "; ".join(problems))

    def cmd_orders(self, _args):
        """Print the table of all orders."""
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, _args):
        """Print the event log of every rider."""
        print(self.display.render_rider_log(self._riders()))

    def cmd_map(self, _args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self._riders(),
                                      self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by extra ticks.

        Args:
            args: Optional number of ticks (1-1000, default 1).
        """
        count = 1
        if args:
            if not args[0].isdigit():
                raise ValueError("tick count must be a positive integer")
            count = int(args[0])
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s); time is now {self.system.time}.")

    def cmd_save(self, args):
        """Save the simulation state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else config.DEFAULT_STATE_FILE
        persistence.save_state(path)
        print(f"State saved to {path}.")

    def cmd_load(self, args):
        """Load the simulation state from a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else config.DEFAULT_STATE_FILE
        persistence.load_state(path)
        print(f"State loaded from {path}.")

    def cmd_history(self, _args):
        """Print the numbered command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()

    # ------------------------------------------------------------------
    def _riders(self):
        """Return the current rider list from the global store."""
        return list(globalvar.get_value("riders", []))


def setup_logging(debug=False):
    """Configure file logging, and console logging when debugging.

    Args:
        debug: When True, also log DEBUG messages to stderr.
    """
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if debug:
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.DEBUG)
        logging.getLogger().addHandler(console)


def main(argv=None):
    """Parse arguments, set up logging and run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--debug", action="store_true",
                        help="print debug logs to stderr")
    parser.add_argument("--load", metavar="FILE",
                        help="load a saved state file at startup")
    args = parser.parse_args(argv)

    setup_logging(args.debug)
    app = DispatchApp()
    if args.load:
        try:
            persistence.load_state(args.load)
            print(f"State loaded from {args.load}.")
        except (OSError, ValueError) as exc:
            print(f"Error: could not load state: {exc}")
    try:
        app.run()
    except Exception:  # noqa: BLE001
        logger.exception("Fatal error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
