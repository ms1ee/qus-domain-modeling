"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import globalvar  # noqa: E402
import persistence  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for the command list."
)
MAX_TICKS_PER_COMMAND = 10000


class DispatchApp:
    """Interactive application tying together all managers."""

    def __init__(self, config: dict) -> None:
        """Initialise global state and build the command table.

        Args:
            config: Loaded configuration dictionary.
        """
        self.config = config
        self.system = init_system()
        persistence.apply_config(config)
        self.orders = OrderManager(self.system)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.commands = {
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
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _active_orders():
        """Return orders that are not yet completed."""
        return [order for order in globalvar.get_value("orders", [])
                if order.status != "completed"]

    @staticmethod
    def _completed_count() -> int:
        """Return the number of completed orders."""
        return sum(1 for order in globalvar.get_value("orders", [])
                   if order.status == "completed")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args) -> None:
        """Create an order and show assignment details and route map."""
        tokens = list(args)
        if not tokens:
            line = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            tokens = line.split()
        coords = self.inputs.parse_coordinates(tokens)
        result = self.orders.submit(coords)
        order = result["order"]
        rider = result["rider"]

        print(f"Order #{order.id} created at tick {order.created_time}")
        print(f"  Restaurant input {order.raw_res_pos} -> grid point "
              f"{order.res_pos} (cell col {order.res_pos[0] // 100}, "
              f"row {order.res_pos[1] // 100})")
        print(f"  Customer input   {order.raw_cus_pos} -> grid point "
              f"{order.cus_pos} (cell col {order.cus_pos[0] // 100}, "
              f"row {order.cus_pos[1] // 100})")
        if result["new_rider"]:
            print(f"  New rider added: yes (rider #{self.system.riders[-1].rider_id})")
        else:
            print("  New rider added: no")

        if rider is None:
            print("  Order is pending: no rider available. "
                  "Use 'tick' to retry dispatch.")
            return

        print(f"  Assigned to rider #{rider.rider_id} "
              f"(state: {rider.state_name}, "
              f"active orders: {len(rider.active_orders())})")
        route = self.planner.trace(rider.x, rider.y, *order.res_pos)
        route += self.planner.trace(*order.res_pos, *order.cus_pos)[1:]
        distance = self.planner.route_length(route)
        ticks = math.ceil(distance / rider.speed) if rider.speed else 0
        print(f"  Speed: {rider.speed} units/tick | route length: "
              f"{distance} units | estimated time: {ticks} tick(s)")
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self._active_orders(),
                                      route=route))

    def cmd_status(self, args) -> None:
        """Print funds, riders and their order lists."""
        print(self.display.format_status(self.system.funds,
                                         self.system.tick,
                                         self.system.riders))

    def cmd_orders(self, args) -> None:
        """Print details for every order."""
        print(self.display.format_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args) -> None:
        """Print the status-change log of every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self._active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_count(args, default=1,
                                        maximum=MAX_TICKS_PER_COMMAND)
        completed_before = self._completed_count()
        riders_before = len(self.system.riders)
        for _ in range(count):
            self.system.advance(1)
            self.orders.process_pending()
        completed = self._completed_count() - completed_before
        new_riders = len(self.system.riders) - riders_before
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")
        print(f"  Orders completed: {completed} | new riders: {new_riders} "
              f"| pending orders: {len(self.orders.pending)}")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, text in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {text}")

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        print(self.display.format_help())

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.shutdown()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        """Persist the system state to disk."""
        path = self.config.get("state_file", "dispatch_state.json")
        if persistence.save_state(path):
            print(f"State saved to {path}. Goodbye.")
        else:
            print("Could not save state. Goodbye.")

    def run(self) -> None:
        """Run the interactive command loop until quit."""
        print(BANNER)
        while self.system.is_running():
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                name, args = self.inputs.parse(line)
                self.commands[name](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. The system keeps running; "
                      "see the log for details.")
            for problem in self.system.check_consistency():
                print(f"Consistency fix applied: {problem}")
        self.shutdown()


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    config = persistence.load_config()
    logging.basicConfig(
        filename=config.get("log_file", "dispatch.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = DispatchApp(config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
