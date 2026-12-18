"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from order_model import STATUS_ASSIGNED, STATUS_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order; prompts if no coordinates given
  status               (st) Show funds, time, riders and their orders
  orders               (o)  Show all orders with details
  riders               (r)  Show every rider status change log
  map                  (m)  Show the ASCII map with riders and orders
  tick [n]             (t)  Advance simulated time by n ticks (default 1)
  save [path]               Save state to JSON (default dispatch_state.json)
  history                   List previously entered commands
  !!                        Repeat the last command
  help                 (h)  Show this help
  quit / exit          (q)  Leave the program
Coordinates are integers 0-800 (restaurant_x restaurant_y customer_x customer_y)."""


class DispatchApp:
    """Owns the managers and runs the interactive command loop."""

    def __init__(self, reader=None) -> None:
        """Initialise the system and all managers.

        Args:
            reader: Optional line reader, mainly for testing.
        """
        init_system()
        self.system = SystemManager()
        self.order_manager = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "history": self.cmd_history,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the running flag is cleared."""
        print("Food Delivery Dispatch Simulator")
        self.cmd_help([])
        while self.system.is_running():
            try:
                line = self.inputs.read_line()
                if not line:
                    continue
                command, args = self.inputs.parse(line)
                self.handlers[command](args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error while handling command")
                print("Error: unexpected failure; system state preserved. "
                      "See dispatch.log.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _find_rider(self, rider_id: Optional[int]):
        """Return the rider with the given ID, or None."""
        for rider in self.system.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    @staticmethod
    def _build_route(rider, order) -> List[tuple]:
        """Build the full polyline rider -> restaurant -> customer."""
        first = PathPlanner.route_points(rider.x, rider.y, *order.res_pos)
        second = PathPlanner.route_points(*order.res_pos, *order.cus_pos)
        return first + second[1:]

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and show the route map.

        Args:
            args: Empty (interactive prompt) or four coordinate tokens.
        """
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords

        riders_before = len(self.system.riders)
        order = self.order_manager.create_order(rx, ry, cx, cy)
        self.order_manager.dispatch_pending()
        new_rider = len(self.system.riders) > riders_before

        print(f"Order #{order.id} created at tick {order.created_tick}")
        print(f"Restaurant grid point: {order.res_pos}   "
              f"Customer grid point: {order.cus_pos}")
        print(f"New rider added: {'yes' if new_rider else 'no'}")

        if order.status != STATUS_ASSIGNED:
            print("No rider available (no riders or insufficient funds). "
                  "The order stays pending.")
            return

        rider = self._find_rider(order.rider_id)
        route = self._build_route(rider, order)
        total = sum(PathPlanner.manhattan(a, b)
                    for a, b in zip(route, route[1:]))
        ticks = math.ceil(total / rider.speed)
        print(f"Assigned rider: #{rider.rider_id} "
              f"(speed {rider.speed} units/tick, "
              f"{STATE_NAMES[rider.state]})")
        print(f"Planned route: {total} units, about {ticks} tick(s). "
              f"Use 'tick N' to advance time.")
        print("Route map:")
        print(self.display.render_map(riders=[rider], orders=[order],
                                      route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        print(self.display.render_status(self.system.funds,
                                         self.system.current_time(),
                                         self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        print(self.display.render_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded rider status change."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.order_manager.all_orders()
                  if o.status != STATUS_COMPLETED]
        print(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time.

        Args:
            args: Optional number of ticks.
        """
        count = 1
        if args:
            count = InputManager.parse_int(args[0], 1,
                                           MAX_TICKS_PER_COMMAND, "Tick count")
        completed_before = sum(1 for o in self.order_manager.all_orders()
                               if o.status == STATUS_COMPLETED)
        for _ in range(count):
            self.system.tick()
            self.order_manager.dispatch_pending()
        completed_after = sum(1 for o in self.order_manager.all_orders()
                              if o.status == STATUS_COMPLETED)
        busy = sum(1 for r in self.system.riders if not r.is_idle())
        print(f"Advanced {count} tick(s); now at tick "
              f"{self.system.current_time()}. Orders completed: "
              f"{completed_after - completed_before}. Riders busy: {busy}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save state to a JSON file.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else "dispatch_state.json"
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command list."""
        print(HELP_TEXT)

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def main() -> int:
    """Configure logging and run the application.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
