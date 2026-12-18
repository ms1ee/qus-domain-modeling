"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with:  python src/main.py
"""

import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
import globalvar  # noqa: E402
import rider as rider_module  # noqa: E402
import system as system_module  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from order_model import STATUS_COMPLETED  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system  # noqa: E402

LOG_FILE = "dispatch.log"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Place an order: restaurant x y, customer x y (0-1000).
                           Prompts for the values if omitted.
  status [st]              Show system funds and every rider's state and orders.
  orders [o]               Show details of all orders.
  riders [r]               Show the event log of all riders.
  map [m]                  Show the ASCII map with riders and active orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  history [h]              Show the command history.
  !!                       Repeat the last command.
  help [?]                 Show this help.
  quit [q] / exit [x]      Save state and exit."""


class DispatchApp:
    """Interactive application that wires the simulator modules together."""

    def __init__(self, cfg):
        """Initialize the system and all managers.

        Args:
            cfg: Configuration dict from config.load_config().
        """
        self.cfg = cfg
        system_module.INITIAL_FUNDS = cfg["initial_funds"]
        system_module.RECRUIT_COST = cfg["recruit_cost"]
        system_module.RECRUIT_MIN_FUNDS = cfg["recruit_min_funds"]
        rider_module.RIDER_SPEED = cfg["rider_speed"]

        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager(self.system)
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive command loop until the system stops."""
        print("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except EOFError:
                line = "quit"
            except KeyboardInterrupt:
                print()
                line = "quit"
            if not line.strip():
                continue
            try:
                command, args = self.inputs.resolve(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the simulator alive
                logging.exception("Unexpected error while running '%s'", command)
                print(f"Unexpected error: {exc}. Attempting state recovery.")
                self.check_consistency()

    def check_consistency(self):
        """Repair rider states and drop invalid pending orders after an error."""
        try:
            riders = globalvar.get_value("riders", []) or []
            for current in riders:
                current.repair_state()
            self.orders.pending_orders = [
                order for order in self.orders.pending_orders
                if order.status != STATUS_COMPLETED
            ]
            logging.info("Consistency check completed")
        except Exception:  # pragma: no cover - last resort
            logging.exception("Consistency check failed")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order from four coordinates and assign it.

        Args:
            args: Optional list of four coordinate strings. Prompts if empty.
        """
        tokens = args
        if not tokens:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).replace(",", " ").split()
        values = InputManager.parse_coordinates(tokens)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])

        result = self.orders.submit(restaurant, customer)
        order = result["order"]
        rider = result["rider"]

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant grid point: {order.restaurant_pos}")
        print(f"Customer grid point:   {order.customer_pos}")
        if result["new_rider_added"]:
            added = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            print(f"New rider added: yes (rider {added}), funds now {self.system.funds}")
        else:
            print("New rider added: no")

        if rider is None:
            print("No rider available; the order remains pending.")
            return

        print(f"Assigned rider: #{rider.rider_id} ({rider.state_name()}, "
              f"{len(rider.active_orders())} active order(s))")
        route = self.planner.plan_route((rider.x, rider.y), [order.restaurant_pos, order.customer_pos])
        estimated = math.ceil(route.total_distance / rider.speed) if rider.speed else 0
        print(f"Route for rider #{rider.rider_id}: speed {rider.speed} units/tick, "
              f"distance {route.total_distance} units, estimated time {estimated} tick(s)")
        print("Route map:")
        print(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.render_status())

    def cmd_orders(self, args):
        """Print the details of all orders."""
        print(self.display.render_orders(globalvar.get_value("orders", []) or []))

    def cmd_riders(self, args):
        """Print the status-change log of all riders."""
        print(self.display.render_rider_log())

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [o for o in (globalvar.get_value("orders", []) or [])
                  if o.status != STATUS_COMPLETED]
        print(self.display.render_map(orders=active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.
        """
        count = InputManager.parse_tick_count(args)
        before = self._completed_count()
        for _ in range(count):
            self.orders.recruit_for_pending()
            self.orders.dispatch_pending()
            self.system.tick()
        after = self._completed_count()
        print(f"Advanced {count} tick(s); now at tick {self.system.tick_count}. "
              f"Orders completed: {after - before}. Pending orders: "
              f"{len(self.orders.pending_orders)}.")

    def cmd_history(self, args):
        """Print the accepted command history."""
        if not self.inputs.command_history:
            print("No commands entered yet.")
            return
        for index, text in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>4}  {text}")

    def cmd_help(self, args):
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Save the simulation state and stop the main loop."""
        snapshot = self.build_snapshot()
        if config.save_state(snapshot):
            print(f"State saved to {config.DEFAULT_STATE_PATH}.")
        print("Goodbye.")
        self.system.stop()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _completed_count():
        """Return how many orders are completed."""
        return sum(1 for o in (globalvar.get_value("orders", []) or [])
                   if o.status == STATUS_COMPLETED)

    def build_snapshot(self):
        """Build a JSON-serialisable snapshot of parameters, riders and orders.

        Returns:
            Dict suitable for config.save_state().
        """
        riders = globalvar.get_value("riders", []) or []
        orders = globalvar.get_value("orders", []) or []
        return {
            "config": self.cfg,
            "funds": self.system.funds,
            "tick": self.system.tick_count,
            "rider_id_counter": self.system.rider_id_counter,
            "riders": [current.to_dict() for current in riders],
            "orders": [order.to_dict() for order in orders],
        }


BANNER_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def main():
    """Configure logging, load configuration and run the application."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format=BANNER_LOG_FORMAT,
    )
    cfg = config.load_config(config.DEFAULT_CONFIG_PATH)
    app = DispatchApp(cfg)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
