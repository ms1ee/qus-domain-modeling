"""Entry point of the food delivery dispatch simulator.

Run with: ``python src/main.py`` (Python 3.10+, standard library only).
"""

import logging
import math
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, load_config

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800).
                           Prompts for the coordinates if none are given.
  status [st]              Show funds, tick, riders and their orders.
  orders [o]               Show all orders with time, distance and rider.
  riders [r]               Show every rider's status-change log.
  map [m]                  Show the ASCII map with riders and orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  save [path] [sv]         Save state to JSON (default dispatch_data.json).
  history [hist]           Show command history.
  !! / !n                  Repeat the last command / history entry n.
  help [h, ?]              Show this help.
  quit [q] / exit [e]      Leave the program."""


class DispatchApp:
    """Command-line controller wiring the simulator modules together."""

    def __init__(self, input_manager=None):
        """Create the application and its subsystems.

        Args:
            input_manager: Optional InputManager (for testing or custom input).
        """
        self.system = SystemManager()
        self.orders = OrderManager()
        self.system.order_manager = self.orders
        self.display = DisplayManager()
        self.inputs = input_manager or InputManager()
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
        """Run the interactive command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        if self.system.try_recruit():
            print(f"Initial rider R{self.system.riders[-1].rider_id} recruited.")
        print("Type 'help' for the command list.")
        while globalvar.get_value("running"):
            try:
                line = self.inputs.read_command()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            name, args = self.inputs.parse_command(line)
            if name is None:
                continue
            handler = self._commands.get(name)
            if handler is None:
                print(f"Unknown command '{name}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:  # Error recovery: keep the program alive.
                logger.exception("Unexpected error while running command '%s'", name)
                print("An unexpected error occurred; the system state was checked and recovered.")
                self.system.check_consistency()

    def cmd_start(self, args):
        """Create an order, assign it to a rider and show the route map."""
        coords = self.inputs.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords
        riders_before = len(self.system.riders)
        added = self.system.try_recruit()
        order = self.orders.create_order((rx, ry), (cx, cy))
        print(f"Order #{order.id} created: {order.as_list()}")
        print(f"Restaurant grid centre: {order.res_pos}   Customer grid centre: {order.cus_pos}")
        if added:
            new_rider = self.system.riders[-1]
            print(f"New rider added: yes (R{new_rider.rider_id})")
        else:
            print("New rider added: no")
        rider = self.orders.assign_order(order)
        if rider is None:
            print("No rider is available; the order has been queued as pending.")
            return
        queued_ahead = len(rider.orders) - 1
        route = PathPlanner.plan_sequence(rider.position, [order.res_pos, order.cus_pos])
        pickup_len = PathPlanner.route_length(rider.position, PathPlanner.plan(rider.position, order.res_pos))
        delivery_len = PathPlanner.route_length(order.res_pos, PathPlanner.plan(order.res_pos, order.cus_pos))
        eta = (1 + math.ceil(pickup_len / rider.speed) + 1 + math.ceil(delivery_len / rider.speed) + 1
               if rider.speed > 0 else None)
        print(self.display.format_assignment(rider, order, route, eta, queued_ahead))
        if riders_before != len(self.system.riders):
            logger.info("Rider count increased to %s", len(self.system.riders))

    def cmd_status(self, args):
        """Print the system snapshot."""
        print(self.display.format_status(
            self.system.funds, self.system.tick, self.system.riders, len(self.orders.pending)))

    def cmd_orders(self, args):
        """Print the table of all orders."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change log of every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map of riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"tick count must be an integer, got '{args[0]}'")
            if not 1 <= count <= 1000:
                raise InputError("tick count must be between 1 and 1000")
        for _ in range(count):
            riders_before = len(self.system.riders)
            completed = self.system.tick_once()
            if len(self.system.riders) > riders_before:
                print(f"[tick {self.system.tick}] New rider added: R{self.system.riders[-1].rider_id}")
            for order in completed:
                print(f"[tick {self.system.tick}] Order #{order.id} delivered by R{order.rider_id} "
                      f"(distance {order.distance}, time {order.time_taken}, "
                      f"efficiency {order.efficiency})")
        print(f"Now at tick {self.system.tick}; funds {self.system.funds}; "
              f"riders {len(self.system.riders)}; pending orders {len(self.orders.pending)}")

    def cmd_save(self, args):
        """Persist the simulation state to a JSON file."""
        path = args[0] if args else config.DATA_FILE
        if self.system.save_state(path):
            print(f"State saved to {path}")
        else:
            print(f"Could not save state to {path}; see the log for details.")

    def cmd_history(self, args):
        """Print the command history."""
        print(self.inputs.format_history())

    def cmd_help(self, args):
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        globalvar.set_value("running", False)
        print("Goodbye.")


def _setup_logging():
    """Configure logging to the log file, falling back to warnings on stderr."""
    try:
        logging.basicConfig(
            filename=config.LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (unused; reserved for future options).

    Returns:
        Process exit code.
    """
    _setup_logging()
    load_config()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
