"""Command-line entry point for the food delivery dispatch simulator.

Run from the ``src`` directory or with ``python src/main.py``.
"""

import argparse
import logging
import math
import random
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [a]  Create an order: restaurant then customer coordinates (0-800).
  status [s]               Show system funds, riders and their orders.
  orders [o]               Show details of all orders.
  riders [r]               Show the status change log of all riders.
  map [m]                  Show the ASCII street map with riders and orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  save [path] [w]          Save the system state to a JSON file.
  history                  Show command history. '!!' repeats the last command.
  help [h, ?]              Show this help.
  quit [q] / exit [x]      Leave the program."""


def setup_logging(log_file, debug):
    """Configure logging to a file and optionally to the console."""
    level = logging.DEBUG if debug else logging.INFO
    handlers = []
    try:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    except OSError as exc:
        print(f"Warning: cannot open log file {log_file}: {exc}", file=sys.stderr)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.DEBUG if debug else logging.WARNING)
    handlers.append(console)
    logging.basicConfig(
        level=level,
        handlers=handlers,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class Application:
    """Interactive command loop: one ``tick`` advances the simulated clock."""

    def __init__(self, reader=None):
        """Initialise the system, managers and the command interface."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.input = InputManager(reader=reader)
        self._handlers = {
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the command loop until the user quits or input closes."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input.read_line()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted.")
                break
            if not line.strip():
                continue
            try:
                self.dispatch(line)
            except CommandError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # keep the simulator alive on bugs
                logger.exception("Unexpected failure handling '%s'", line)
                print(f"Unexpected error ({exc}); the system state was preserved.")
        print("Goodbye.")

    def dispatch(self, line):
        """Resolve shortcuts and history, then run the matching command."""
        text = line.strip()
        if text == "!!":
            previous = self.input.last_command
            if previous is None:
                raise CommandError("no previous command to repeat")
            text = previous
            print(f"Repeating: {text}")
        name, args = self.input.parse_command(text)
        self.input.add_history(text)
        self._handlers[name](args)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order, assign a rider and show the route."""
        if args:
            tokens = args
        else:
            tokens = self.input.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.input.parse_order_coordinates(tokens)
        order, rider, new_added = self.orders.create_order(coords)

        pickup = PathPlanner.plan(rider.position, order.res_pos)
        delivery = PathPlanner.plan(order.res_pos, order.cus_pos)
        pickup_len = PathPlanner.route_length(pickup)
        delivery_len = PathPlanner.route_length(delivery)
        eta_ticks = (math.ceil(pickup_len / rider.speed)
                     + math.ceil(delivery_len / rider.speed))
        route = PathPlanner.plan_route(rider.position,
                                       [order.res_pos, order.cus_pos])
        queued_ahead = rider.load - 1

        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant: {order.res_pos}  cell {PathPlanner.grid_cell(*order.res_pos)}")
        print(f"  Customer:   {order.cus_pos}  cell {PathPlanner.grid_cell(*order.cus_pos)}")
        if new_added:
            print(f"  New rider added: #{rider.rider_id} (cost {config.RIDER_COST}, "
                  f"funds now {self.system.funds})")
        else:
            print("  No new rider added.")
        print(f"  Assigned rider: #{rider.rider_id} at {rider.position}, "
              f"speed {rider.speed} units/tick, queued orders ahead: {queued_ahead}")
        print(f"  Route: pickup {pickup_len} + delivery {delivery_len} = "
              f"{pickup_len + delivery_len} units")
        print(f"  Estimated time: {eta_ticks} ticks (use 'tick' to advance the clock)")
        print("Route map:")
        print(self.display.render_map(self.system.riders,
                                      self.orders.active_orders(), route=route))

    def cmd_status(self, args):
        """Show the system snapshot."""
        print(self.display.format_status(self.system.funds, self.system.current_tick,
                                         self.system.riders))
        issues = self.system.check_consistency()
        if issues:
            print("Consistency issues:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("Consistency: OK")

    def cmd_orders(self, args):
        """Show the order table."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Show the rider status change log."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation clock and report new events."""
        steps = self.input.parse_positive_int(
            args, default=1, maximum=config.MAX_TICKS_PER_COMMAND)
        start_tick = self.system.current_tick
        self.system.advance(steps)
        events = []
        for rider in self.system.riders:
            for entry in rider.log:
                if entry["tick"] > start_tick:
                    events.append(entry)
        events.sort(key=lambda e: (e["tick"], e["rider_id"]))
        print(f"Advanced {steps} tick(s); now at tick {self.system.current_tick}.")
        for entry in events:
            order = "" if entry["order_id"] is None else f" order #{entry['order_id']}"
            print(f"  tick {entry['tick']}: rider #{entry['rider_id']} "
                  f"{entry['event']}{order} at ({entry['x']}, {entry['y']})")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """List previously entered commands."""
        history = self.input.history
        if not history:
            print("(no history)")
            return
        for index, entry in enumerate(history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()


def main(argv=None):
    """Parse options, configure the program and run the interactive loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit status.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=config.DEFAULT_CONFIG_FILE,
                        help="JSON file overriding system parameters")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="file receiving log output")
    parser.add_argument("--debug", action="store_true",
                        help="echo debug logging to the console")
    parser.add_argument("--seed", type=int, default=None,
                        help="random seed for reproducible rider placement")
    args = parser.parse_args(argv)

    setup_logging(args.log_file, args.debug)
    if args.seed is not None:
        random.seed(args.seed)
    config.load_config(args.config)

    try:
        app = Application()
        app.run()
    except Exception:
        logger.exception("Fatal error in dispatch simulator")
        print("Fatal error; see the log file for details.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
