"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE]``. Every iteration of the main
loop reads one command, executes it, and then advances the simulation by one
tick.
"""

import argparse
import logging
import math
import sys

import constants as C
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from system import init_system

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for commands. Each command advances the simulation one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status  (st)         Funds, riders, their state and order lists
  orders  (o)          Details of all orders
  riders  (r)          Log of every rider status change
  map     (m)          ASCII map with riders, orders and routes
  tick [n]  (t)        Advance the simulation n ticks (default 1)
  save [file] (w)      Save state to a JSON file
  history  (hist)      Show command history
  !! / !n              Repeat last command / history entry n
  help  (h, ?)         Show this help
  quit  (q) / exit (e) Exit the simulator
"""


class Application:
    """Interactive command loop and command handlers."""

    def __init__(self, system, reader=None):
        """Create the application.

        Args:
            system: SystemManager returned by init_system().
            reader: Optional callable used to read input (defaults to input).
        """
        self.system = system
        self.order_manager = OrderManager()
        self.inputs = InputManager()
        self.display = DisplayManager()
        self._reader = reader or input
        self._commands = {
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
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until quit or end of input."""
        print(WELCOME)
        while self.system.is_running:
            try:
                raw = self._reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.process(raw)
            except EOFError:
                print()
                break
            if self.system.is_running:
                self.system.tick()

    def process(self, raw):
        """Execute one raw input line.

        Args:
            raw: Line typed by the user.
        """
        try:
            line = self.inputs.expand(raw)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        if not line:
            return
        self.inputs.record(line)
        name, args = self.inputs.split(line)
        handler = self._commands.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            print(f"Error: {exc}")
        except EOFError:
            raise
        except Exception:
            logger.exception("command failed: %s", line)
            print("Internal error: the command was aborted. "
                  "State was checked and the details were logged.")
            self.system.check_consistency()

    def _prompt(self, text):
        """Prompt the user for a line of input."""
        return self._reader(text)

    def cmd_start(self, args):
        """Create an order, assign a rider and show the planned route."""
        tokens = args if args else self._prompt(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        ).replace(",", " ").split()
        coords = self.inputs.parse_coordinates(tokens)
        order = self.order_manager.create_order(coords)

        riders = self.system.riders
        riders_before = len(riders)
        rider = find_best_rider_for_order(order)
        if rider is None:
            print("No rider is available and funds are insufficient to "
                  "recruit one. Order rejected.")
            return
        new_rider = len(self.system.riders) > riders_before
        self.order_manager.assign(order, rider)

        points, distance = rider.preview_route(order)
        ticks = rider.estimated_ticks(distance)
        print(f"Order #{order.id} accepted at tick {order.start_time}.")
        print(f"  Restaurant (grid) : {order.restaurant_pos}")
        print(f"  Customer (grid)   : {order.customer_pos}")
        print(f"  Assigned rider    : #{rider.rider_id} "
              f"(speed {rider.speed}/tick, at {rider.position})")
        if new_rider:
            print(f"  New rider added   : yes (funds now "
                  f"{self.system.funds})")
        else:
            print("  New rider added   : no")
        print(f"  Route distance    : {distance} units, "
              f"estimated {ticks} tick(s) (preview from current position)")
        print(self.display.render_preview(rider, points, order))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        print(self.display.render_status(
            self.system.funds, self.system.simulated_time, self.system.riders))

    def cmd_orders(self, args):
        """Show the details of all orders."""
        print(self.display.render_orders(self.system.orders))

    def cmd_riders(self, args):
        """Show every recorded rider status change."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders, orders and routes."""
        routes = [[rider.position] + list(rider.route)
                  for rider in self.system.riders if rider.route]
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.orders,
            routes=routes))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self.inputs.parse_int(args[0], "tick count")
            if not 1 <= count <= C.MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and "
                    f"{C.MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        print(f"Simulated time is now {self.system.simulated_time} tick(s).")

    def cmd_save(self, args):
        """Persist the current state to a JSON file."""
        path = args[0] if args else C.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"cannot write '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Show the command history."""
        if not self.inputs.command_history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args):
        """Show the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the simulation loop."""
        self.system.stop()
        print("Goodbye.")


def setup_logging(log_file, debug):
    """Configure logging to a file (and stderr for warnings in debug mode)."""
    level = logging.DEBUG if debug else logging.WARNING
    handlers = []
    try:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    except OSError:
        pass
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=level,
        handlers=handlers,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="log file path")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    args = parser.parse_args(argv)

    setup_logging(args.log_file, args.debug)
    system = init_system(args.config)
    app = Application(system)
    try:
        app.run()
    except KeyboardInterrupt:
        print()
    print("Simulation ended.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
