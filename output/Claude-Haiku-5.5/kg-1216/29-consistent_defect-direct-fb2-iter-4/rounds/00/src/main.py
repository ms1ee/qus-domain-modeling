"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--config config.json] [--verbose]

Commands:
    start [rx ry cx cy]  Create an order, show the route map and run the
                         simulation until the order is delivered.
    status               Show system funds, riders and their orders.
    orders               Show all orders with timing and efficiency.
    riders               Show every rider status change event.
    map                  Show the ASCII map of riders and active orders.
    tick [n]             Advance the simulation by n ticks (default 1).
    save [file]          Write a JSON snapshot of the current state.
    history              List previously entered commands.
    help                 Show command help.
    quit / exit          Leave the program.
"""

import argparse
import logging
import sys
from typing import Any, Callable, Dict, List, Optional

import config
import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderError, OrderManager
from order_model import Order
from path_planner import PathPlanner, Point
from rider import Rider
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Order input (0-1000 each); runs delivery to completion (alias: s)
  status               System funds, riders and their orders (alias: st)
  orders               All orders with time, distance, efficiency (alias: o)
  riders               Rider status-change events (alias: r)
  map                  ASCII map of riders and active orders (alias: m)
  tick [n]             Advance simulation by n ticks (alias: t)
  save [file]          Save JSON snapshot of riders/orders/funds
  history              Show command history (use !! or !n to repeat)
  help                 Show this help (alias: h, ?)
  quit / exit          Leave the program (alias: q)
Coordinates are snapped to the top-left corner of their 100x100 grid cell."""


class DispatchApp:
    """Interactive application wiring the managers together.

    Attributes:
        settings: Loaded configuration dictionary.
        system: The ``SystemManager``.
        orders: The ``OrderManager``.
        planner: Path planner used for route previews.
        display: Display helper.
        inputs: Input parser and history.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the application.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        self.settings: Dict[str, Any] = config.load_config(config_path)
        self.system: SystemManager = init_system()
        globalvar.set_value("funds", int(self.settings["starting_funds"]))
        self.system.recruit_threshold = int(self.settings["recruit_threshold"])
        self.system.recruit_cost = int(self.settings["recruit_cost"])
        self.system.rider_speed = int(self.settings["rider_speed"])
        self.orders = OrderManager(self.system)
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.max_ticks = int(self.settings["max_ticks_per_order"])
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> int:
        """Run the interactive command loop until the system stops.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                text, command, args = self.inputs.resolve(line)
                self.inputs.record(text)
                self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except OrderError as exc:
                print(f"Order rejected: {exc}")
            except Exception as exc:  # pylint: disable=broad-except
                logger.exception("Unexpected failure while handling %r", line)
                print(f"Unexpected error: {exc}. Attempting state recovery...")
                for issue in self.system.check_consistency(repair=True):
                    print(f"  - repaired: {issue}")
        print("Goodbye.")
        return 0

    def _dispatch(self, command: str, args: List[str]) -> None:
        """Invoke the handler registered for ``command``."""
        self._handlers[command](args)

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, preview the route and simulate it to completion."""
        if args:
            tokens = args
        else:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.inputs.parse_coordinates(tokens)

        result = self.orders.create_order((coords[0], coords[1]), (coords[2], coords[3]))
        order: Order = result["order"]
        rider: Rider = result["rider"]
        new_rider: bool = result["new_rider"]

        start: Point = rider.position
        to_restaurant = self.planner.plan_multi(start, [order.res_pos])
        to_customer = self.planner.plan_multi(order.res_pos, [order.cus_pos])
        route: List[Point] = [start] + to_restaurant + to_customer
        distance = PathPlanner.path_length(start, to_restaurant + to_customer)
        eta = -(-distance // rider.speed) if rider.speed > 0 else 0

        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant grid position: {order.res_pos}")
        print(f"  Customer grid position:   {order.cus_pos}")
        if new_rider:
            print(f"  New rider added: Rider {rider.rider_id} (cost {self.system.recruit_cost})")
        else:
            print("  New rider added: no")
        print(f"  Assigned rider: Rider {rider.rider_id} at {start}, state {rider.state_name}")
        print(f"  Rider speed: {rider.speed} units/tick")
        print(f"  Route length: {distance} units, estimated time: {eta} ticks")
        print(
            self.display.render_map(
                self.system.riders, self.orders.active_orders(), route=route
            )
        )
        print("Running delivery simulation...")

        ticks = 0
        while order.status != Order.COMPLETED and ticks < self.max_ticks:
            self.system.advance(1)
            ticks += 1

        if order.status == Order.COMPLETED:
            print(
                f"Order #{order.id} delivered at tick {order.completed_tick} "
                f"(time taken: {order.time_taken} ticks, efficiency: {order.efficiency} units/tick)."
            )
        else:
            print(
                f"Warning: order #{order.id} not delivered within {self.max_ticks} ticks; "
                f"current status: {order.status}."
            )

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(
            self.display.render_status(
                self.system.funds, self.system.riders, self.system.tick
            )
        )

    def _cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.render_orders(self.orders.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the rider status-change event log."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock."""
        count = self.inputs.parse_tick_count(args)
        self.system.advance(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Write the snapshot file."""
        path = args[0] if args else str(self.settings["snapshot_file"])
        config.save_snapshot(path, self._snapshot())
        print(f"Snapshot saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.inputs.history:
            print("(history is empty)")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}: {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _snapshot(self) -> Dict[str, Any]:
        """Build a JSON-serialisable snapshot of the whole system."""
        return {
            "tick": self.system.tick,
            "funds": self.system.funds,
            "settings": self.settings,
            "riders": [rider.to_dict() for rider in self.system.riders],
            "orders": [order.to_dict() for order in self.orders.all_orders()],
        }


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments and run the dispatch simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = DispatchApp(config_path=args.config)
        return app.run()
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
