"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` (optionally ``--config`` and ``--save``).
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order_model import to_grid_index  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system, load_config  # noqa: E402

try:  # enables line editing and up/down history on supported platforms
    import readline  # noqa: F401
except ImportError:
    pass

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]   [a]  Create an order (restaurant, then customer)
  status                [s]  Funds, riders and their states
  orders                [o]  Details of all orders
  riders                [r]  Status change log for all riders
  map                   [m]  ASCII map of riders and active orders
  tick [n]              [t]  Advance the simulation by n ticks (default 1)
  history               [h]  Show command history
  help                  [?]  Show this help
  quit / exit           [q]  Exit the program
Coordinates are integers in the range 0-800."""


class DispatchApp:
    """Interactive application wiring commands to the system modules.

    Attributes:
        manager (SystemManager): The simulation state.
        display (DisplayManager): Output formatter.
        inp (InputManager): Command parser and history.
        save_path (str | None): Snapshot file written on exit.
    """

    def __init__(self, manager, save_path=None):
        """Create the application.

        Args:
            manager: Initialised SystemManager.
            save_path: Optional JSON file to write when the program exits.
        """
        self.manager = manager
        self.display = DisplayManager()
        self.inp = InputManager()
        self.save_path = save_path
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.manager.running_state:
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.inp.record(line)
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. Repairing system state...")
                self._report(self.manager.check_consistency())
        if self.save_path:
            try:
                self.manager.save(self.save_path)
                print(f"State saved to {self.save_path}")
            except OSError as exc:
                print(f"Could not save state: {exc}")
        print("Goodbye.")

    def execute(self, line):
        """Dispatch one command line to its handler."""
        command, args = self.inp.parse_command(line)
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for commands.")
            return
        handler(args)

    @staticmethod
    def _report(messages):
        """Print consistency-check messages, if any."""
        for message in messages:
            print(f"[recovery] {message}")

    def cmd_start(self, args):
        """Create an order, recruit if needed, assign and show the route."""
        tokens = list(args)
        if len(tokens) != 4:
            tokens = input("Enter restaurant_x restaurant_y customer_x "
                           "customer_y (0-800): ").split()
        rest_x, rest_y, cust_x, cust_y = InputManager.parse_coordinates(
            tokens)

        order_manager = self.manager.order_manager
        order = order_manager.create_order(rest_x, rest_y, cust_x, cust_y)
        pending = len(order_manager.pending_orders())
        new_rider = self.manager.recruit_if_needed(pending)
        rider = order_manager.dispatch(order)
        if rider is None:
            print("No rider is available; the order remains pending.")
            return

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant: input ({rest_x}, {rest_y}) -> grid cell "
              f"({to_grid_index(rest_x)}, {to_grid_index(rest_y)}), "
              f"center {order.res_pos}")
        print(f"Customer:   input ({cust_x}, {cust_y}) -> grid cell "
              f"({to_grid_index(cust_x)}, {to_grid_index(cust_y)}), "
              f"center {order.cus_pos}")
        if new_rider is not None:
            print(f"New rider R{new_rider.rider_id} recruited (cost 300). "
                  f"Funds: {self.manager.funds}")
        print(f"Assigned to rider R{rider.rider_id} "
              f"(state {rider.state}, {len(rider.orders)} order(s) queued).")

        planner = PathPlanner()
        waypoints = planner.plan_sequence(
            rider.position(), [order.res_pos, order.cus_pos])
        text, _eta = self.display.describe_route(rider, waypoints)
        print(text)
        route_points = [rider.position()] + waypoints
        print(self.display.render_map(self.manager.riders,
                                      order_manager.active_orders(),
                                      route=route_points))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        print(self.display.render_status(self.manager))

    def cmd_orders(self, _args):
        """Print details of all orders."""
        print(self.display.render_orders(self.manager.order_manager.orders))

    def cmd_riders(self, _args):
        """Print the status change log of all riders."""
        print(self.display.render_riders(self.manager.riders))

    def cmd_map(self, _args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            self.manager.riders,
            self.manager.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation and print the events that occurred."""
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            events = self.manager.tick()
            for event in events:
                order_text = ("-" if event["order_id"] is None
                              else f"#{event['order_id']}")
                print(f"t={event['time']} R{event['rider_id']} "
                      f"{event['event']} order={order_text} "
                      f"at ({event['x']}, {event['y']})")
            self._report(self.manager.check_consistency())
        print(f"Simulated time: {self.manager.simulated_time}")

    def cmd_history(self, _args):
        """Print the command history."""
        history = self.inp.command_history
        if not history:
            print("No commands entered yet.")
            return
        for index, line in enumerate(history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.manager.running_state = False


def configure_logging(level, log_file=None):
    """Configure the root logger.

    Args:
        level: Level name such as "WARNING" or "DEBUG".
        log_file: Optional file path; defaults to stderr.
    """
    kwargs = {"filename": log_file, "filemode": "a"} if log_file else {}
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        **kwargs)


def main(argv=None):
    """Parse arguments, initialise the system and run the interactive loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save", help="write a JSON state snapshot on exit")
    parser.add_argument("--log-level", default="WARNING",
                        help="logging level (DEBUG, INFO, WARNING, ...)")
    parser.add_argument("--log-file", help="write logs to this file")
    args = parser.parse_args(argv)

    configure_logging(args.log_level, args.log_file)
    if args.config:
        load_config(args.config)
    manager = init_system()
    app = DispatchApp(manager, args.save)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
