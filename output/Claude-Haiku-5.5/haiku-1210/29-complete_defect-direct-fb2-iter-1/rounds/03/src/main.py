"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import sys
from typing import List

import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import STATE_FILE, SystemManager, save_state

LOG_FILE = "dispatch.log"
TICKING_COMMANDS = {"start", "status", "orders", "riders", "map"}
MAX_TICK_BATCH = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Place an order (restaurant, then customer); prompts if no values given
  status [st]              Show funds and every rider's state and orders
  orders [o]               Show all orders with time, distance and rider
  riders [r]               Show the status-change log of every rider
  map [m]                  Show the ASCII map with riders and orders
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  save [file]              Save config, riders and orders as JSON
  history [hist]           Show previously entered commands
  help [h, ?]              Show this help
  quit [q] / exit [x]      Leave the program

Each command (start, status, orders, riders, map) advances the simulation by one tick.
Coordinates are integers in the range 0-800."""


class DispatchApp:
    """Interactive application that wires the modules together."""

    def __init__(self, inp: InputManager = None) -> None:
        """Create the application components.

        Args:
            inp: Optional input manager (useful for testing).
        """
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inp = inp or InputManager()
        self.handlers = {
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
        """Run the main loop until the user quits."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for the command list.")
        while globalvar.get_value("running", True):
            try:
                name, args = self.inp.read_command()
            except KeyboardInterrupt:
                print()
                name, args = "exit", []
            if not name:
                continue
            handler = self.handlers.get(name)
            if handler is None:
                print(f"Unknown command '{name}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
                if name in TICKING_COMMANDS:
                    self.system.tick()
            except ValueError as exc:
                print(f"Input error: {exc}")
            except KeyboardInterrupt:
                print()
                break
            except Exception as exc:  # noqa: BLE001 - keep the program alive
                logging.exception("Unexpected error while running '%s'", name)
                print(f"Unexpected error: {exc}. The system has been checked and continues.")
                self._recover()
        print("Goodbye.")

    def _recover(self) -> None:
        """Log consistency issues after an unexpected error."""
        for issue in self.system.check_consistency():
            logging.warning("Consistency issue: %s", issue)

    def cmd_start(self, args: List[str]) -> None:
        """Place an order, assign a rider and show the planned route.

        Args:
            args: Optional four coordinates; prompts are shown if omitted.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if args:
            coords = InputManager.parse_order_coordinates(args)
        else:
            coords = self.inp.prompt_order_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        rx, ry, cx, cy = coords
        new_riders = self.system.check_recruitment()
        order = self.orders.create_order([rx, ry], [cx, cy])
        rider = self.orders.assign_order(order)
        if rider is None:
            print(f"Order #{order.id} cancelled: no rider available "
                  f"(funds {self.system.get_funds()}).")
            return

        route = self._build_route(rider, order)
        total_units = PathPlanner.route_length(route)
        speed = max(1, rider.speed)
        eta = math.ceil(total_units / speed) if total_units else 0
        queued = len(rider.orders) - 1

        print(f"Order #{order.id} created at tick {order.created_at}.")
        print(f"  Restaurant input ({rx}, {ry}) -> grid cell "
              f"{PathPlanner.to_cell(*order.restaurant)} centre {order.restaurant}")
        print(f"  Customer   input ({cx}, {cy}) -> grid cell "
              f"{PathPlanner.to_cell(*order.customer)} centre {order.customer}")
        if new_riders:
            print(f"  New rider added: yes (rider #{rider.rider_id}, "
                  f"{new_riders} recruited)")
        else:
            print("  New rider added: no")
        queue_text = f", queued behind {queued} order(s)" if queued > 0 else ""
        print(f"  Assigned rider: #{rider.rider_id} ({rider.speed} units/tick){queue_text}")
        print(f"  Route: {total_units} units, estimated {eta} ticks")
        print(self.display.render_map(self.system.riders(),
                                      self.orders.active_orders(), route))

    def _build_route(self, rider, order) -> List[tuple]:
        """Return the planned route rider -> restaurant -> customer.

        Args:
            rider: Assigned rider.
            order: Newly assigned order.

        Returns:
            Ordered list of points for display and ETA calculation.
        """
        points = [rider.position]
        points += PathPlanner.plan_route(rider.position, order.restaurant)
        points += PathPlanner.plan_route(order.restaurant, order.customer)
        return points

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        riders = self.system.riders()
        print(self.display.status_text(self.system.get_funds(), riders,
                                       globalvar.get_value("tick", 0)))
        issues = self.system.check_consistency()
        if issues:
            print("Consistency issues detected:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.orders_text(globalvar.get_value("orders")))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change history of every rider."""
        print(self.display.riders_text(self.system.riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders(),
                                      self.orders.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (1-1000).

        Raises:
            ValueError: If the count is invalid.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICK_BATCH:
                raise ValueError(f"tick count must be between 1 and {MAX_TICK_BATCH}")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: {globalvar.get_value('tick', 0)}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else STATE_FILE
        try:
            save_state(path)
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.inp.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:4d}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system.init_system()
    DispatchApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
