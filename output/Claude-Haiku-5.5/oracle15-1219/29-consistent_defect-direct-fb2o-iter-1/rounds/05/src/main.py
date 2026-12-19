"""Command-line entry point for the Food Delivery Order Dispatch simulator."""

import logging
import os
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, validate_coordinates
from path_planner import PathPlanner
from system import SystemManager, init_system, run_tick

logger = logging.getLogger("dispatch.main")

DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer (0-1000)
  status               (st) Show funds, riders and their orders
  orders               (o)  Show every order with times and distances
  riders               (r)  Show every rider's status change log
  tick [n]             (t)  Advance simulated time by n ticks (default 1)
  map                  (m)  Show the 16x16 ASCII map
  save [file]          (w)  Save state as JSON (default dispatch_state.json)
  history              (hist) Show command history
  !! / !n                   Repeat the last command / history entry n
  help                 (h)  Show this help
  quit                 (q)  Exit (also: exit)"""


class DispatchApp:
    """Interactive application wiring the managers to user commands."""

    def __init__(self, input_manager: Optional[InputManager] = None) -> None:
        """Initialise the system and the command handlers."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = input_manager or InputManager()

    def run(self) -> None:
        """Run the command loop until quit or end of input."""
        print("Food Delivery Order Dispatch System. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args, text = self.inputs.resolve_line(line)
                if command is None:
                    continue
                self.inputs.record(text)
                self.dispatch(command, args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected failure while handling command")
                print("Unexpected error occurred; the system state was kept. "
                      "See the log for details.")
        print("Goodbye.")

    def dispatch(self, command: str, args: List[str]) -> None:
        """Route a resolved command to its handler."""
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }
        handlers[command](args)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign it and show the route."""
        if not args:
            coords = self.inputs.prompt_coordinates()
        elif len(args) == 4:
            coords = validate_coordinates(args)
        else:
            raise ValueError("start needs 4 coordinates: rx ry cx cy")

        rx, ry, cx, cy = coords
        order = self.orders.create_order(rx, ry, cx, cy)
        print(f"Order #{order.id}: restaurant grid point {order.res_pos}, "
              f"customer grid point {order.cus_pos}")

        new_riders = self.system.recruit_while_needed()
        if new_riders:
            for rider in new_riders:
                print(f"New rider added: #{rider.rider_id} "
                      f"(funds now {self.system.funds})")
        else:
            print(f"No new rider added (funds: {self.system.funds})")

        rider = self.orders.assign_order(order)
        if rider is None:
            print(f"No rider available; order #{order.id} stays pending.")
            return

        estimate = self.orders.estimate(rider, order)
        print(f"Assigned to rider #{rider.rider_id} "
              f"(status: {rider.state_name}, active orders: "
              f"{len(rider.active_orders())})")
        print(f"Speed: {rider.speed} units/tick | distance: "
              f"{estimate['distance']} units | estimated time: "
              f"{estimate['ticks']} ticks")
        route = PathPlanner.plan_route((rider.x, rider.y),
                                       [order.res_pos, order.cus_pos])
        print(self.display.render_map(self.system.riders, [order], route=route,
                                      start=(rider.x, rider.y)))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.funds, self.system.riders, self.system.tick,
            pending=self.system.pending_order_count()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for every order."""
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status change log for all riders."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick expects a whole number of ticks") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            for message in run_tick(self.orders):
                print(message)
        print(f"Simulated time is now tick {self.system.tick}.")

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.orders.all_orders()
                  if o.status != "completed"]
        print(self.display.render_map(self.system.riders, active))

    def cmd_save(self, args: List[str]) -> None:
        """Save system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        self.system.save_state(path)
        print(f"State saved to {os.path.abspath(path)}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        history = self.inputs.history
        if not history:
            print("No commands yet.")
            return
        for index, text in enumerate(history, start=1):
            print(f"{index:>3}: {text}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main() -> int:
    """Start the interactive simulator.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
