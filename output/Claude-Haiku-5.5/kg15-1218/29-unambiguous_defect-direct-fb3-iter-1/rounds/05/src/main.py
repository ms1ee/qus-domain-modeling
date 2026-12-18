"""Command-line entry point for the food delivery dispatch simulator.

Run from the src directory:  python main.py
"""

import logging
import math
import os
import sys

import globalvar
import order as dispatch
import system
from display import DisplayManager
from input_manager import InputManager
from order_model import Order
from rider import STATE_NAMES

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [a]   Create an order (restaurant and customer, 0-800)
  status [s]                Show funds, time, riders, and their orders
  orders [o]                Show details of all orders
  riders [r]                Show the status-change history of all riders
  map [m]                   Show the ASCII map
  tick [n] [t]              Advance the simulation by n ticks (default 1)
  save [w]                  Save state to JSON
  history [y]               Show command history
  !!                        Repeat the previous command
  help [h, ?]               Show this help
  quit [q] / exit [x]       Exit the program"""


class Application:
    """Wires the input, display, and simulation modules together."""

    def __init__(self) -> None:
        """Create the application components."""
        self.inputs = InputManager()
        self.display = DisplayManager()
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
        """Run the interactive main loop until the system is stopped."""
        system.init_system()
        print("Food Delivery Order Dispatch Simulator (8x8 grid, 800x800 units)")
        print(HELP_TEXT)
        while system.is_running():
            try:
                name, args = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not name:
                continue
            handler = self.commands.get(name)
            if handler is None:
                print(f"Unknown command '{name}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # Error recovery: keep the session alive.
                logger.exception("command '%s' failed", name)
                print(f"Unexpected error: {exc}. The system state has been preserved.")
        print("Dispatch simulator stopped. Goodbye.")

    def cmd_start(self, args) -> None:
        """Create an order, recruit if needed, assign it, and show the route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        if coords is None:
            print("Order input cancelled.")
            return

        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        riders_before = len(system.get_riders())
        added = system.recruit_if_needed()
        if not system.get_riders():
            globalvar.get_value("orders").remove(order)
            print("No riders available and insufficient funds to recruit one.")
            return

        rider = dispatch.assign_order(order)
        route_points, steps = rider.planned_route()
        eta = math.ceil(steps / rider.speed) if rider.speed else 0

        print(f"Order #{order.id} accepted at tick {order.start_time}.")
        print(f"Restaurant grid position: {order.res_pos}")
        print(f"Customer grid position:   {order.cus_pos}")
        if added and len(system.get_riders()) > riders_before:
            new_rider = system.get_riders()[-1]
            print(f"New rider recruited: yes (rider #{new_rider.rider_id})")
        else:
            print("New rider recruited: no")
        print(
            f"Assigned rider: #{rider.rider_id}  speed={rider.speed} units/tick  "
            f"state={STATE_NAMES.get(rider.state)}  queued orders={len(rider.orders)}"
        )
        print(f"Order distance: {order.distance} units")
        print(f"Route length: {steps} units, estimated time: {eta} tick(s)")
        print(self.display.render_map(routes=[route_points]))
        print(DisplayManager.LEGEND)

    def cmd_status(self, args) -> None:
        """Print the system snapshot."""
        print(self.display.status_text())

    def cmd_orders(self, args) -> None:
        """Print every order's details."""
        print(self.display.orders_text())

    def cmd_riders(self, args) -> None:
        """Print every rider's recorded status changes."""
        print(self.display.riders_text())

    def cmd_map(self, args) -> None:
        """Print the current ASCII map."""
        print(self.display.render_map())
        print(DisplayManager.LEGEND)

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = InputManager.parse_int(args[0], "tick count", 1, 1000)
        before = sum(1 for o in globalvar.get_value("orders") or [] if o.status == "completed")
        for _ in range(count):
            if not system.is_running():
                break
            system.tick()
        after = sum(1 for o in globalvar.get_value("orders") or [] if o.status == "completed")
        print(
            f"Advanced {count} tick(s). Simulated time: {globalvar.get_value('time')}. "
            f"Orders completed in this step: {after - before}. "
            f"System funds: {system.get_funds()}."
        )

    def cmd_save(self, args) -> None:
        """Save the simulation state to the configured JSON file."""
        path = system.save_state()
        print(f"State saved to {os.path.abspath(path)}")

    def cmd_history(self, args) -> None:
        """Print the command history of this session."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        system.stop()


def main() -> int:
    """Configure logging and start the interactive application.

    Returns:
        Process exit code.
    """
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    logging.basicConfig(
        level=getattr(logging, level_name, logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    Application().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
