"""Command-line entry point for the food delivery dispatch simulator.

Run from the ``src`` directory:  ``python main.py [config.json]``
"""

import logging
import math
import sys
from typing import Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800) and assign a rider
  status (st)          Show funds, tick, riders and their orders
  orders (o)           Show all order details
  riders (r)           Show every recorded rider status change
  map (m)              Show the ASCII street map with riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  history (hist)       Show command history
  !! / !n              Repeat the last command / command number n
  save [file] (sv)     Save the system state as JSON
  load [file] (ld)     Load the system state from JSON
  help (h, ?)          Show this help
  quit (q) / exit (e)  Leave the program"""


class DispatchCLI:
    """Interactive command loop tying together all modules.

    Attributes:
        system: The SystemManager facade.
        orders: The OrderManager.
        display: The DisplayManager.
        inputs: The InputManager.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and the command handlers.

        Args:
            config_path: Optional configuration file path.
        """
        self.system: SystemManager = init_system(config_path)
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
            "history": self.cmd_history,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the running flag is cleared."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Type 'quit' to exit.")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                logging.getLogger(__name__).warning("Input error: %s", exc)
            except Exception:  # keep the session alive on unexpected errors
                logging.getLogger(__name__).exception("Unexpected error")
                print("An unexpected error occurred; state preserved. "
                      "See dispatch.log.")

    def execute(self, line: str) -> None:
        """Expand, record and dispatch one command line.

        Args:
            line: Raw command text.
        """
        expanded = self.inputs.expand_history(line)
        self.inputs.record(expanded)
        command, args = self.inputs.parse(expanded)
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the list.")
            return
        handler(args)

    def cmd_start(self, args: str) -> None:
        """Create an order, assign a rider and show the planned route.

        Args:
            args: Optional inline coordinates; prompted for when empty.
        """
        text = args.strip() or self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
        try:
            values = InputManager.parse_coordinates(text)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return
        res_pos, cus_pos = OrderManager.parse_order_input(values)
        order = self.orders.create_order(res_pos, cus_pos)
        riders = globalvar.get_value("riders")
        before = len(riders)
        rider = self.orders.assign_order(order)
        if rider is None:
            print(f"Order #{order.id} created but no rider is available and "
                  "funds are insufficient to recruit one.")
            return
        new_rider = len(riders) > before
        to_pickup = PathPlanner.plan(rider.position, order.res_access)
        to_customer = PathPlanner.plan(order.res_access, order.cus_access)
        route = [rider.position] + to_pickup + to_customer
        steps = len(route) - 1
        eta = math.ceil(steps / rider.speed) if steps else 0
        print(f"Order #{order.id} created.")
        print(f"Restaurant grid position : {order.res_pos}")
        print(f"Customer grid position   : {order.cus_pos}")
        print("New rider recruited      : "
              + (f"yes (rider #{rider.rider_id})" if new_rider else "no"))
        print(f"Assigned rider           : #{rider.rider_id} | speed "
              f"{rider.speed} units/tick | orders ahead in queue: "
              f"{len(rider.orders) - 1}")
        print(f"Estimated route          : {steps} units, about {eta} tick(s) "
              "(excluding queued orders)")
        print(self.display.render_map(riders=[rider], orders=[order],
                                      route=route))

    def cmd_status(self, _args: str) -> None:
        """Print the system status snapshot.

        Args:
            _args: Unused.
        """
        print(self.display.render_status())

    def cmd_orders(self, _args: str) -> None:
        """Print the table of all orders.

        Args:
            _args: Unused.
        """
        print(self.display.render_orders(self.orders.list_orders()))

    def cmd_riders(self, _args: str) -> None:
        """Print every recorded rider status change.

        Args:
            _args: Unused.
        """
        print(self.display.render_rider_logs(globalvar.get_value("riders")))

    def cmd_map(self, _args: str) -> None:
        """Print the ASCII map with riders and active orders.

        Args:
            _args: Unused.
        """
        print(self.display.render_map())

    def cmd_tick(self, args: str) -> None:
        """Advance the simulation and print the resulting events.

        Args:
            args: Optional number of ticks.
        """
        count = InputManager.parse_tick_count(args)
        events = self.system.tick(count)
        print(f"Advanced {count} tick(s). Current time: {self.system.time}")
        if not events:
            print("No status changes.")
        for rider_id, entry in events:
            order = entry["order_id"]
            suffix = "" if order is None else f" (order #{order})"
            print(f"  [t{entry['tick']}] Rider #{rider_id}: "
                  f"{entry['event']}{suffix} at ({entry['x']}, {entry['y']})")

    def cmd_history(self, _args: str) -> None:
        """Print the command history.

        Args:
            _args: Unused.
        """
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_save(self, args: str) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = self.system.save(InputManager.parse_optional_path(args))
        print(f"System state saved to {path}")

    def cmd_load(self, args: str) -> None:
        """Load the system state from a JSON file.

        Args:
            args: Optional file path.
        """
        path = InputManager.parse_optional_path(args) or \
            globalvar.config_value("state_file")
        self.system.load(path)
        print(f"System state loaded from {path}")

    def cmd_help(self, _args: str) -> None:
        """Print the command list.

        Args:
            _args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, _args: str) -> None:
        """Stop the main loop.

        Args:
            _args: Unused.
        """
        self.system.shutdown()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Configure logging, build the CLI and run it.

    Args:
        argv: Command-line arguments; the first one may name a config file.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else "config.json"
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cli = DispatchCLI(config_path)
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
