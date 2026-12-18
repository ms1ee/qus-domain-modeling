"""Command-line entry point for the Food Delivery Order Dispatch simulator.

The main loop performs one simulated tick per iteration. Each iteration
reads and executes one command, then advances the simulation by one tick.
"""

import argparse
import logging
import sys

from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start  (s)  [rx ry cx cy]  Place an order: restaurant then customer (0-800)
  status (st)                Funds, time, and every rider's state and orders
  orders (o)                 Details of all orders
  riders (r)                 Status-change log for every rider
  map    (m)                 ASCII map with riders, restaurants and customers
  wait   (w)  [n]            Advance the simulation n extra ticks (default 1)
  save   (v)  [path]         Save state to a JSON file
  history (hi)               Show command history
  help   (h, ?)              Show this help
  quit   (q) / exit (x)      Leave the program
Shortcuts: !! repeats the last command, !N repeats history entry N.
Each loop iteration advances the simulation by one tick."""

DEFAULT_SAVE_PATH = "dispatch_state.json"


class DispatchApp:
    """Wires the managers together and runs the interactive loop."""

    def __init__(self, config_path=None):
        """Initialize the system, optionally loading a configuration file.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inputs = InputManager()
        if config_path:
            if self.system.load_config(config_path):
                self.system.funds = self.system.config["starting_funds"]
            else:
                print(f"Warning: could not load configuration from {config_path}; using defaults.")
        self.system.recruit_riders()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the system stops or input ends."""
        print("Food Delivery Order Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            try:
                self.process_line(raw)
            except Exception:  # Error recovery: keep the simulation alive.
                logger.exception("Unexpected error while processing command")
                print("Error: an unexpected problem occurred; system state was preserved.")
            problems = self.system.check_consistency()
            for problem in problems:
                logger.warning("Consistency check: %s", problem)
            if self.system.is_running:
                self.system.advance_tick()
        print("Goodbye.")

    def process_line(self, raw):
        """Parse and execute one command line.

        Args:
            raw: Raw text entered by the user.
        """
        if not raw.strip():
            return
        try:
            name, args = self.inputs.parse(raw)
        except CommandError as exc:
            print(f"Error: {exc}")
            return
        try:
            self.handlers[name](args)
        except CommandError as exc:
            print(f"Error: {exc}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _prompt_coordinates(self):
        """Interactively ask for the four order coordinates."""
        prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
        try:
            tokens = input(prompt).replace(",", " ").split()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        return tokens

    def cmd_start(self, args):
        """Handle `start`: validate coordinates, recruit, create and dispatch an order."""
        tokens = args if args else self._prompt_coordinates()
        if tokens is None:
            return
        coords = self.inputs.parse_coordinates(tokens)
        new_riders = self.system.recruit_riders()
        order = self.orders.create_order(coords[0:2], coords[2:4])
        rider = self.orders.dispatch(order)
        if rider is None:
            route = []
            speed = int(self.system.config["rider_speed"])
        else:
            start = (rider.x, rider.y)
            stops = [order.restaurant_cell, order.customer_cell]
            route = [start] + self.planner.plan_multi_destination(start, stops)
            speed = rider.speed
        print(self.display.format_order_submission(order, rider, new_riders, route, speed))

    def cmd_status(self, args):
        """Handle `status`: print the system snapshot."""
        print(self.display.format_status(self.system, self.orders.pending_count))

    def cmd_orders(self, args):
        """Handle `orders`: print the order table."""
        print(self.display.format_orders(globalvar_orders()))

    def cmd_riders(self, args):
        """Handle `riders`: print every rider's status-change log."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Handle `map`: print the ASCII map of the current state."""
        print(self.display.format_map(self.system.riders, globalvar_orders()))

    def cmd_wait(self, args):
        """Handle `wait [n]`: advance the simulation n additional ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError("wait expects a positive integer")
            if count < 1 or count > 100000:
                raise CommandError("wait count must be between 1 and 100000")
        for _ in range(count):
            self.system.advance_tick()
        print(f"Advanced {count} tick(s); simulated time is now {self.system.tick}.")

    def cmd_save(self, args):
        """Handle `save [path]`: write the system state to JSON."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        if self.system.save_state(path):
            print(f"State saved to {path}.")
        else:
            print(f"Error: could not write {path}.")

    def cmd_history(self, args):
        """Handle `history`: list previously entered commands."""
        entries = self.inputs.history
        if not entries:
            print("No commands in history.")
            return
        for index, entry in enumerate(entries, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Handle `help`: print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle `quit` / `exit`: stop the main loop."""
        self.system.stop()


def globalvar_orders():
    """Return the full order history from the global store."""
    import globalvar
    return globalvar.get_value("orders", [])


def main(argv=None):
    """Parse command-line arguments and run the simulator.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: WARNING)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp(config_path=args.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
