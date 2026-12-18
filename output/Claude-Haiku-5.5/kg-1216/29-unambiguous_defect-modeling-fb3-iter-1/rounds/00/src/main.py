"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Type ``help`` for the command list.
"""

import logging
import math
import sys

import system
from display import DisplayManager
from globalvar import get_value, set_value
from grid import PathPlanner
from input_manager import InputManager
from order import OrderManager

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order; prompts if coordinates omitted
  status               (st) Show funds, riders and their orders
  orders               (o)  Show all order details
  riders               (r)  Show every rider status change log
  map                  (m)  Show the ASCII map of riders and orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [file]               Save state to JSON (default simulation_state.json)
  history                   Show command history
  !!                        Repeat the previous command
  help                 (h)  Show this help
  quit / exit          (q)  Leave the program
Coordinates are integers in the range 0-800."""


class App:
    """Interactive application wiring the managers together.

    Attributes:
        ui (InputManager): Command reader and validator.
        display (DisplayManager): Output renderer.
        orders (OrderManager): Order creation and dispatch.
        planner (PathPlanner): Route computation for the start command.
    """

    def __init__(self):
        system.init_system()
        self.ui = InputManager()
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.planner = PathPlanner()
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
        }

    def run(self):
        """Run the main command loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        try:
            while get_value("running"):
                line = self.ui.read_line()
                try:
                    name, args = self.ui.parse(line)
                except ValueError as exc:
                    print(f"Error: {exc}")
                    continue
                if name is None:
                    continue
                try:
                    self.handlers[name](args)
                except KeyboardInterrupt:
                    raise
                except Exception as exc:  # Error recovery keeps the loop alive.
                    logging.exception("Command '%s' failed", name)
                    print(f"Unexpected error: {exc}. Attempting state recovery.")
                    system.check_consistency()
        except KeyboardInterrupt:
            print()
        print("Goodbye.")

    def cmd_start(self, args):
        """Create an order, dispatch it and show the route map."""
        if args:
            try:
                coords = InputManager.parse_coordinates(args)
            except ValueError as exc:
                print(f"Error: {exc}")
                return
        else:
            line = input("Enter restaurant_x restaurant_y customer_x customer_y: ")
            try:
                coords = InputManager.parse_coordinates(line.split())
            except ValueError as exc:
                print(f"Error: {exc}")
                return
        rx, ry, cx, cy = coords
        order = self.orders.create_order((rx, ry), (cx, cy))
        added = system.ensure_rider_available()
        rider = self.orders.dispatch(order)
        if rider is None:
            order.status = "rejected"
            print("No rider available: insufficient funds or rider capacity reached.")
            return
        if added:
            new_rider = get_value("riders")[-1]
            print(f"New rider #{new_rider.rider_id} recruited "
                  f"(cost {system.config.setting('recruitment_cost')}, "
                  f"funds left {get_value('funds')}).")
        print(f"Order #{order.id} created at tick {get_value('current_tick')}.")
        print(f"  Restaurant input ({rx},{ry}) -> grid center {order.res_pos}")
        print(f"  Customer   input ({cx},{cy}) -> grid center {order.cus_pos}")
        queue_position = len(rider.orders) - 1
        print(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick, "
              f"queue position {queue_position}).")
        path = self.planner.route_through(
            [rider.position, order.restaurant_access, order.customer_access]
        )
        distance = self.planner.path_length(path)
        eta = math.ceil(distance / rider.speed) if rider.speed else 0
        print(f"Route: distance {distance} units, estimated time {eta} ticks "
              f"(pickup then delivery).")
        print(self.display.render_map(riders=get_value("riders"),
                                      orders=self.orders.active_orders(),
                                      route=path))
        print(self.display.render_legend())

    def cmd_status(self, _args):
        """Show the system status snapshot."""
        print(self.display.render_status(
            get_value("funds"), get_value("current_tick"),
            get_value("riders"), len(self.orders.active_orders())))

    def cmd_orders(self, _args):
        """Show the detail table of all orders."""
        print(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, _args):
        """Show the status change log of all riders."""
        print(self.display.render_rider_logs(get_value("riders")))

    def cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(riders=get_value("riders"),
                                      orders=self.orders.active_orders()))
        print(self.display.render_legend())

    def cmd_tick(self, args):
        """Advance the simulation clock by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Error: tick count must be an integer.")
                return
            if not 1 <= count <= 1000:
                print("Error: tick count must be between 1 and 1000.")
                return
        tick_value = get_value("current_tick")
        for _ in range(count):
            tick_value, events = system.tick()
            for rider_id, entry in events:
                order = entry["order_id"] if entry["order_id"] is not None else "-"
                print(f"  [t={entry['time']}] Rider #{rider_id}: "
                      f"{entry['event']} (order #{order})")
        for issue in system.check_consistency():
            print(f"Warning: {issue}")
        print(f"Simulation at tick {tick_value}. Funds: {get_value('funds')}")

    def cmd_save(self, args):
        """Persist the current state to a JSON file."""
        path = args[0] if args else "simulation_state.json"
        try:
            system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_history(self, _args):
        """Print the accepted command history."""
        if not self.ui.command_history:
            print("No commands entered yet.")
            return
        for index, command in enumerate(self.ui.command_history, start=1):
            print(f"{index:>4}  {command}")

    @staticmethod
    def cmd_help(_args):
        """Print the help text."""
        print(HELP_TEXT)

    @staticmethod
    def cmd_quit(_args):
        """Stop the main loop."""
        set_value("running", False)


def main():
    """Configure logging and run the interactive simulator."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = App()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
