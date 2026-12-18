"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import os
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from globalvar import get_value
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner, path_length
from system import init_system, SystemManager

logger = logging.getLogger("dispatch")

BANNER = """Food Delivery Dispatch Simulator
Commands: start [rx ry cx cy] | status | orders | riders | map | tick [n]
          save [file] | history | help | quit   (shortcuts: a s o r m t w h q, !! repeats)
Coordinates are integers in 0-800. Each 100x100 block is one grid cell."""

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y) and assign a rider.
  status               Show funds, riders and their states/orders.
  orders               Show all orders with timing and distance.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance simulated time by n ticks (default 1, max 1000).
  save [file]          Save configuration, riders and orders to JSON.
  history              Show previously entered commands.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: a=start s=status o=orders r=riders m=map t=tick w=save h=help q=quit, !! = repeat last."""

DEFAULT_SAVE_FILE = "dispatch_state.json"
DEFAULT_CONFIG_FILE = "dispatch_config.json"
MAX_TICKS_PER_COMMAND = 1000


class DispatchApp:
    """Interactive application wiring the managers together.

    Attributes:
        system: The SystemManager holding funds, riders and clock.
        order_manager: Creates and assigns orders.
        display: Formats output.
        inputs: Parses and records commands.
        planner: Computes routes for previews.
    """

    def __init__(self, config_path: Optional[str] = DEFAULT_CONFIG_FILE) -> None:
        """Initialise the system and the managers.

        Args:
            config_path: Optional JSON config file with parameter overrides.
        """
        self.system: SystemManager = init_system(config_path)
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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
        }

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        print(BANNER)
        while self.system.running_state:
            raw = self.inputs.read_line("dispatch> ")
            if not raw:
                continue
            try:
                self.handle_line(raw)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:
                logger.exception("Unexpected failure while handling %r", raw)
                print("An unexpected error occurred; state was preserved. Check the log for details.")
                self._recover()

    def _recover(self) -> None:
        """Repair global state after an unexpected failure."""
        riders = get_value("riders", [])
        if not isinstance(riders, list):
            logger.warning("Rider list corrupted; resetting to empty list")
            self.system.riders.clear() if hasattr(self.system.riders, "clear") else None

    def handle_line(self, line: str) -> None:
        """Expand shortcuts, record the command and dispatch it.

        Args:
            line: Raw user input.

        Raises:
            ValueError: For invalid input that the user should correct.
        """
        expanded = self.inputs.expand(line)
        command, args = self.inputs.parse_command(expanded)
        if not command:
            return
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command {command!r}. Type 'help' for the list of commands.")
            return
        self.inputs.record(expanded)
        handler(args)

    # -------------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit riders if needed and assign the order.

        Args:
            args: Four coordinates, or empty to be prompted for them.
        """
        if not args:
            args = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).replace(",", " ").split()
        values = self.inputs.parse_order_coordinates(args)

        tick = self.system.tick
        order = self.order_manager.create_order(values, tick)
        new_riders = self.system.check_recruitment()
        self.system.add_funds(int(self.system.config["order_fee"]))
        try:
            rider = self.order_manager.assign_order(order)
        except LookupError as exc:
            order.status = "cancelled"
            print(f"Order cancelled: {exc}")
            return
        if rider is None:
            order.status = "cancelled"
            print("Order cancelled: no rider could be assigned.")
            return

        speed = rider.speed
        route = self.planner.plan_route(rider.position, [order.restaurant_pos, order.customer_pos])
        total = path_length(rider.position, route)
        est_ticks = math.ceil(total / speed) if speed else 0
        map_points = [rider.position] + route

        rx, ry = values[0], values[1]
        cx, cy = values[2], values[3]
        print(f"Order #{order.id} created at tick {tick}.")
        print(f"  Restaurant input ({rx},{ry}) -> grid cell {self._grid_text(order.restaurant_pos)}")
        print(f"  Customer input   ({cx},{cy}) -> grid cell {self._grid_text(order.customer_pos)}")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            print(f"  New rider added: yes ({ids})")
        else:
            print("  New rider added: no")
        print(
            f"  Assigned rider: #{rider.rider_id} (speed {speed} units/tick), "
            f"current position {rider.position}"
        )
        print(f"  Route: {' -> '.join(str(p) for p in map_points)}")
        print(f"  Route distance: {total} units, estimated time: {est_ticks} tick(s)")
        print(f"  Order distance (restaurant->customer): {order.distance} units")
        print()
        print(self.display.render_map(self.system.riders, self.order_manager.active_orders(), map_points))

    @staticmethod
    def _grid_text(point) -> str:
        """Format a cell-center point as its grid cell and center."""
        gx, gy = point[0] // 100, point[1] // 100
        gx, gy = min(gx, 7), min(gy, 7)
        return f"({gx},{gy}) center {point}"

    def cmd_status(self, args: List[str]) -> None:
        """Print funds, rider count and each rider's state and orders."""
        print(self.display.render_status(self.system, self.order_manager.active_orders()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.render_orders(self.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the event log of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.order_manager.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time and report newly completed orders.

        Args:
            args: Optional number of ticks.
        """
        count = self.inputs.parse_count(args, default=1, maximum=MAX_TICKS_PER_COMMAND)
        before = {o.id for o in self.order_manager.completed_orders()}
        for _ in range(count):
            self.system.advance_tick()
        finished = [o for o in self.order_manager.completed_orders() if o.id not in before]
        print(f"Advanced {count} tick(s); now at tick {self.system.tick}.")
        if finished:
            for order in finished:
                print(
                    f"  Order #{order.id} delivered by rider #{order.rider_id} "
                    f"(time taken {order.time_taken}, efficiency {order.efficiency})"
                )
        else:
            print("  No orders completed in this interval.")

    def cmd_save(self, args: List[str]) -> None:
        """Save state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else DEFAULT_SAVE_FILE
        orders = [o.to_dict() for o in self.order_manager.orders]
        try:
            self.system.save_state(path, orders)
        except OSError as exc:
            print(f"Could not save to {path!r}: {exc}")
            return
        print(f"State saved to {os.path.abspath(path)}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.command_history:
            print("No commands entered yet.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def main() -> int:
    """Configure logging, then run the interactive application.

    Returns:
        Process exit code.
    """
    level = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    logging.basicConfig(
        level=getattr(logging, level, logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        DispatchApp().run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
