"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE] [--debug]``.
Each ``tick`` advances the simulation by one unit of time for every rider.
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from config import DEFAULT_STATE_FILE, load_config, save_state  # noqa: E402
from display import DisplayManager, format_location, format_route  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner, path_length  # noqa: E402
from rider import STATE_NAMES  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 1000

BANNER = """Food Delivery Order Dispatch System
Type 'help' for commands. Enter coordinates as 0-800 integers."""

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y)  [alias: none]
  status               Show funds, riders and their states           [s]
  orders               Show all orders                               [o]
  riders               Show every rider status-change log entry      [r]
  map                  Show the ASCII map                            [m]
  tick [n]             Advance the simulation by n ticks (default 1) [t]
  save [file]          Save state snapshot as JSON                   [w]
  history              List previous commands
  !! / !n              Repeat last command / repeat command number n
  help                 Show this help                                [h, ?]
  quit | exit          Leave the program                             [q, x]"""


class Simulator:
    """Wires the managers together and dispatches user commands."""

    def __init__(self, config_path=None, input_func=input, output_func=print) -> None:
        """Load configuration, initialise the system and build managers.

        Args:
            config_path: Optional JSON configuration file.
            input_func: Callable used to read input lines.
            output_func: Callable used to print output.
        """
        self.out = output_func
        globalvar.set_value("config", load_config(config_path))
        init_system()
        self.system = SystemManager()
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.inputs = InputManager(input_func=input_func, output_func=output_func)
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
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self.out(BANNER)
        while globalvar.get_value("running", True):
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            except ValueError as exc:
                self.out(f"Error: {exc}")
                continue
            if not line:
                continue
            command, args = InputManager.parse_command(line)
            try:
                handler = self.commands.get(command)
                if handler is None:
                    self.out(f"Unknown command '{command}'. Type 'help' for a list of commands.")
                else:
                    handler(args)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception:  # Error recovery: log, repair and keep running.
                logger.exception("Unexpected failure while running %r", line)
                self.out("An internal error occurred; the system state was checked and repaired.")
            self.system.check_consistency(repair=True)
        globalvar.set_value("running", False)
        self.out("Goodbye.")

    def cmd_start(self, args) -> None:
        """Create an order, assign it and show the planned route.

        Args:
            args: Either four coordinate tokens or none (prompted for input).
        """
        tokens = list(args)
        if len(tokens) < 4:
            tokens += self.inputs.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        values = InputManager.parse_coordinates(tokens)
        restaurant, customer = values[:2], values[2:]

        new_rider = self.system.recruit_if_eligible()
        if new_rider is not None:
            self.out(f"New rider added: R{new_rider.rider_id} "
                     f"(funds now {self.system.funds}).")

        order = self.order_manager.create_order(restaurant, customer)
        self.out(f"Order #{order.id} created at tick {order.start_time}.")
        self.out(f"  Restaurant input {tuple(restaurant)} -> grid center "
                 f"{format_location(order.restaurant)}")
        self.out(f"  Customer input {tuple(customer)} -> grid center "
                 f"{format_location(order.customer)}")

        rider = self.order_manager.assign(order)
        self.order_manager.assign_pending()
        if rider is None:
            self.out("No rider is available; the order is queued and will be assigned "
                     "automatically when a rider becomes free (use 'tick' to advance time).")
            return

        queue_position = len(rider.orders)
        to_pickup = self.planner.plan(rider.position, order.pickup_node)
        to_dropoff = self.planner.plan(order.pickup_node, order.dropoff_node)
        route_points = [rider.position] + to_pickup + to_dropoff
        total = path_length(rider.position, to_pickup + to_dropoff)
        ticks = -(-total // rider.speed) if rider.speed > 0 else 0
        self.out(f"Assigned to rider R{rider.rider_id} (speed {rider.speed} units/tick, "
                 f"queue position {queue_position}).")
        self.out(f"Planned distance: {total} units, estimated {ticks} tick(s).")
        self.out(f"Route: {format_route(route_points)}")
        self.out(self.display.render_map(riders=[rider], orders=[order], route=route_points))

    def cmd_status(self, _args) -> None:
        """Show the system snapshot including consistency issues."""
        issues = self.system.check_consistency(repair=False)
        self.out(self.display.render_status(self.system.funds, self.system.riders,
                                            self.system.time, issues))
        pending = self.order_manager.pending_orders()
        if pending:
            self.out("Pending orders: " + ", ".join(f"#{o.id}" for o in pending))

    def cmd_orders(self, _args) -> None:
        """Show every order created in this session."""
        self.out(self.display.render_orders(self.order_manager.all_orders()))

    def cmd_riders(self, _args) -> None:
        """Show the status-change log of every rider."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, _args) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(riders=self.system.riders,
                                         orders=self.order_manager.active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation.

        Args:
            args: Optional tick count.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        completed_before = {o.id for o in self.order_manager.completed_orders()}
        for _ in range(count):
            self.system.tick()
            self.order_manager.assign_pending()
        newly = [o for o in self.order_manager.completed_orders()
                 if o.id not in completed_before]
        for order in newly:
            self.out(f"Order #{order.id} delivered by R{order.rider_id} at tick "
                     f"{order.complete_time} (time taken {order.time_taken}, "
                     f"efficiency {order.efficiency:.2f} units/tick)")
        self.out(f"Advanced {count} tick(s). Now at tick {self.system.time}. "
                 f"Funds: {self.system.funds}. "
                 f"Active orders: {len(self.order_manager.active_orders())}, "
                 f"pending: {len(self.order_manager.pending_orders())}.")

    def _snapshot(self) -> dict:
        """Build a JSON-serialisable snapshot of the whole system."""
        return {
            "time": self.system.time,
            "funds": self.system.funds,
            "config": globalvar.get_value("config"),
            "riders": [rider.to_dict() for rider in self.system.riders],
            "orders": [order.to_dict() for order in self.order_manager.all_orders()],
            "pending_order_ids": [o.id for o in self.order_manager.pending_orders()],
            "order_history": globalvar.get_value("order_history", []),
        }

    def cmd_save(self, args) -> None:
        """Save the state snapshot to a JSON file.

        Args:
            args: Optional output file path.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            save_state(path, self._snapshot())
        except OSError as exc:
            raise ValueError(f"could not write {path}: {exc}") from None
        self.out(f"State saved to {path}.")

    def cmd_history(self, _args) -> None:
        """Print the command history."""
        if not self.inputs.history:
            self.out("History is empty.")
            return
        for index, command in enumerate(self.inputs.history, 1):
            self.out(f"  {index:3d}  {command}")

    def cmd_help(self, _args) -> None:
        """Print the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, _args) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)


def _setup_logging(debug: bool) -> None:
    """Configure file logging and optional console logging.

    Args:
        debug: When True, also log to stderr at DEBUG level.
    """
    handlers = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None) -> int:
    """Parse arguments and run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON config file")
    parser.add_argument("--debug", action="store_true", help="log debug output to stderr")
    options = parser.parse_args(argv)
    _setup_logging(options.debug)
    try:
        Simulator(config_path=options.config).run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
