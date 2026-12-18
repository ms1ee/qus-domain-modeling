"""Entry point and interactive command loop for the food delivery dispatch simulator.

Each loop iteration reads one command, executes it, then advances the simulated
clock by one tick so that riders keep moving.
"""

import argparse
import logging
import math
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800) and assign a rider
  status [st]              Show system funds and every rider's state and orders
  orders [o]               Show all orders with time, distance and rider
  riders [r]               Show every recorded rider status change
  map [m]                  Show the ASCII map
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  history                  Show command history
  !!                       Repeat the previous command
  help [h] [?]             Show this help
  quit [q] / exit          Save (if --state given) and exit"""


class DispatchShell:
    """Executes parsed user commands against the simulation."""

    def __init__(self, system, order_manager, display, input_manager):
        """Bind the collaborating managers.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_manager: InputManager instance.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.input = input_manager

    def execute(self, line):
        """Execute one raw input line.

        Args:
            line: Raw command line.

        Returns:
            False when the program should terminate, otherwise True.
        """
        if line == "!!":
            previous = self.input.last_command()
            if previous is None:
                print("No previous command.")
                return True
            print(f"Repeating: {previous}")
            line = previous
        command, args = self.input.parse_command(line)
        if command is None:
            return True
        handlers = {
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
        handler = handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return True
        return handler(args) is not False

    def cmd_start(self, args):
        """Create and assign an order, then print the route summary and map."""
        values = self.input.parse_coordinates(args) if args else self.input.prompt_coordinates()
        if values is None:
            print("Order cancelled.")
            return True
        order = self.order_manager.create_order(values)
        rider, new_rider = self.order_manager.assign_order(order)
        route = PathPlanner.plan_route(rider.position, order.res_pos, order.cus_pos)
        length = PathPlanner.route_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        print(f"Order {order.id} accepted.")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")
        print(f"  New rider recruited:   {'yes' if new_rider else 'no'}"
              f" (Rider {rider.rider_id} assigned)" if new_rider
              else f"  New rider recruited:   no (Rider {rider.rider_id} assigned)")
        print(f"  Rider speed: {rider.speed} units/tick")
        print(f"  Route length: {length} units, estimated time: {eta} ticks "
              f"(queue length {len(rider.orders)})")
        print(self.display.render_map(route=route))
        return True

    def cmd_status(self, _args):
        """Print the status snapshot."""
        print(self.display.format_status(self.system.get_funds(),
                                         self.system.get_riders(),
                                         self.system.current_tick()))
        return True

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.format_orders(self.order_manager.list_orders()))
        return True

    def cmd_riders(self, _args):
        """Print every rider status-change record."""
        print(self.display.format_rider_logs(self.system.get_riders()))
        return True

    def cmd_map(self, _args):
        """Print the ASCII map."""
        print(self.display.render_map())
        return True

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Tick count must be an integer.")
                return True
        if not 1 <= count <= 1000:
            print("Tick count must be between 1 and 1000.")
            return True
        for _ in range(count):
            self.system.advance_tick()
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick()}")
        return True

    def cmd_history(self, _args):
        """Print the command history."""
        lines = self.input.history_lines()
        print("\n".join(lines) if lines else "History is empty.")
        return True

    def cmd_help(self, _args):
        """Print help text."""
        print(HELP_TEXT)
        return True

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        return False


def setup_logging(log_path):
    """Configure file logging for debugging.

    Args:
        log_path: Log file path, or None to disable file logging.
    """
    if log_path:
        logging.basicConfig(filename=log_path, level=logging.DEBUG,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    else:
        logging.basicConfig(level=logging.WARNING)


def run(argv=None):
    """Run the interactive simulator.

    Args:
        argv: Optional list of command line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file overriding system parameters")
    parser.add_argument("--state", default=None,
                        help="JSON file to save riders and order history to on exit")
    parser.add_argument("--log", default="dispatch.log",
                        help="log file path (default: dispatch.log)")
    args = parser.parse_args(argv)

    setup_logging(args.log)
    init_system()
    if args.config:
        try:
            config.load_params(args.config)
            print(f"Loaded configuration from {args.config}")
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration ({exc}); using defaults.")
            logger.warning("Configuration load failed: %s", exc)
            init_system()

    system = SystemManager()
    shell = DispatchShell(system, OrderManager(system), DisplayManager(), InputManager())

    print("Food Delivery Dispatch System - type 'help' for commands.")
    print("Map: 800x800 units, 8x8 grid of 100-unit cells.")
    while system.is_running():
        try:
            line = shell.input.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            if not shell.execute(line):
                break
        except ValueError as exc:
            print(f"Error: {exc}")
            logger.info("Input error: %s", exc)
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Unexpected error while executing '%s'", line)
            print(f"Unexpected error: {exc}. System state has been preserved.")
        try:
            system.advance_tick()
            system.check_consistency()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Tick processing failed")
            print("Internal error during tick processing; continuing.")

    if args.state:
        try:
            system.save_state(args.state)
            print(f"State saved to {args.state}")
        except OSError as exc:
            print(f"Could not save state: {exc}")
    print("Goodbye.")
    return 0


def main():
    """Program entry point."""
    sys.exit(run())


if __name__ == "__main__":
    main()
