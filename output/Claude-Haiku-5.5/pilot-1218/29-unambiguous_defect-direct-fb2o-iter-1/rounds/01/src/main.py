"""Command-line entry point of the food delivery dispatch simulator.

Run from the project root with ``python src/main.py``.

Commands:
    start [rx ry cx cy]  create an order (prompts when arguments are omitted)
    status               funds, riders and their orders
    orders               details of all orders
    riders               status-change log of all riders
    tick [n]             advance the simulation by n ticks (default 1)
    history              list previously entered commands
    help                 show the command list
    quit / exit          leave the program
"""

import argparse
import logging
import math
import sys
from typing import List, Optional

import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner

HELP_TEXT = """Commands:
  start [rx ry cx cy]  create an order (restaurant then customer, 0-800)
  status               show funds, riders and their orders
  orders               show all order details
  riders               show every rider status change
  tick [n]             advance simulated time by n ticks (default 1)
  history              show command history
  help                 show this help
  quit / exit          leave the program
Shortcuts: s=start, st=status, o=orders, r=riders, t=tick, h=help, q=quit"""

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self) -> None:
        """Create the application and initialise the system state."""
        system.init_system()
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.input = InputManager()
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        InputManager.enable_line_editing()
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", False):
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args = self.input.parse_command(line)
                if command is None:
                    continue
                self.input.record(line)
                handler = self.commands.get(command)
                if handler is None:
                    print(f"Unknown command '{command}'. Type 'help' for commands.")
                    continue
                handler(args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                logger.exception("Unexpected error while running command")
                print("An internal error occurred; the system state was preserved.")
        system.SystemManager.stop()
        print("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and show the route map.

        Args:
            args: Optional four coordinates; prompts if omitted.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if args:
            text = " ".join(args)
        else:
            text = input("Enter restaurant_x restaurant_y customer_x customer_y: ")
        values = self.input.parse_coordinates(text)
        order = self.order_manager.create_order((values[0], values[1]),
                                                (values[2], values[3]))
        riders_before = len(system.SystemManager.get_riders())
        rider = self.order_manager.dispatch(order)
        new_rider = len(system.SystemManager.get_riders()) > riders_before

        print(f"Order #{order.id}: restaurant grid point {order.res_pos}, "
              f"customer grid point {order.cus_pos}, distance {order.distance}")
        print(f"New rider added: {'yes' if new_rider else 'no'}")
        riders = system.SystemManager.get_riders()
        if rider is None:
            print("No rider available; the order is pending and will be "
                  "dispatched by 'tick' when a rider frees up.")
            return
        route = rider.route_points()
        length = PathPlanner.route_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        print(f"Assigned to Rider #{rider.rider_id} "
              f"(speed {rider.speed} units/tick, state {rider.state_name})")
        print(f"Route length {length} units, estimated {eta} ticks to finish "
              f"all of this rider's orders")
        print(self.display.render_map(riders, globalvar.get_list("orders"), route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot.

        Args:
            args: Ignored.
        """
        print(self.display.format_status(system.SystemManager.funds(),
                                         globalvar.get_value("tick", 0),
                                         system.SystemManager.get_riders()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print all order details.

        Args:
            args: Ignored.
        """
        print(self.display.format_orders(globalvar.get_list("orders")))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status-change log.

        Args:
            args: Ignored.
        """
        print(self.display.format_rider_logs(system.SystemManager.get_riders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation and dispatch pending orders.

        Args:
            args: Optional number of ticks.

        Raises:
            ValueError: If the tick count is invalid.
        """
        count = self.input.parse_tick_count(args)
        delivered_before = len(globalvar.get_list("completed_orders"))
        for _ in range(count):
            system.SystemManager.advance_tick()
            self.order_manager.retry_pending()
        delivered = len(globalvar.get_list("completed_orders")) - delivered_before
        print(f"Advanced {count} tick(s); now at tick "
              f"{globalvar.get_value('tick', 0)}. Orders delivered: {delivered}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        if not self.input.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.input.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        system.SystemManager.stop()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    if options.config:
        try:
            system.load_config(options.config)
        except (OSError, ValueError) as exc:
            print(f"Could not load configuration: {exc}", file=sys.stderr)
            return 1

    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
