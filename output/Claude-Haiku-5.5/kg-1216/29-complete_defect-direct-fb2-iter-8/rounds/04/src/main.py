"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. The command loop reads user commands; the
``tick`` command advances the simulated clock, moving every rider one unit
of movement per tick.
"""

from __future__ import annotations

import logging
import sys

from display import DisplayManager
from grid import point_to_cell
from input_manager import HELP_TEXT, InputManager
from order import OrderManager
from path_planner import PathPlanner, estimate_ticks, route_length
from system import DEFAULT_CONFIG_PATH, DEFAULT_STATE_PATH, SystemManager, init_system

LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 1000
BANNER = "Food Delivery Dispatch System - type 'help' for commands."

LOGGER = logging.getLogger("dispatch")


class DispatchApp:
    """Coordinates the managers and dispatches user commands.

    Attributes:
        system: Funds, rider list and simulation control.
        orders: Order creation and assignment.
        display: Output formatting and map rendering.
        inputs: Command parsing and validation.
        planner: Route planning used for the start command preview.
    """

    def __init__(self, config_path: str = DEFAULT_CONFIG_PATH) -> None:
        """Initialise the system and all managers.

        Args:
            config_path: Optional JSON configuration file to load.
        """
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.system.load_config(config_path)
        self.commands = {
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

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the command loop until the system is stopped."""
        print(BANNER)
        while self.system.is_running():
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            if not line:
                continue
            try:
                command, args = self.inputs.parse(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.commands[command](args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - recover and keep running
                LOGGER.exception("Unexpected error while running '%s'", command)
                print("Unexpected internal error; system state has been preserved.")
        print("Goodbye.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: list[str]) -> None:
        """Create an order, recruit if needed, assign it and show the route."""
        if not args:
            args = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        if len(args) != 4:
            raise ValueError(
                "start requires 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        coords = self.inputs.parse_coordinates(args)
        order = self.orders.create_order(coords)

        new_rider = self.system.recruit_rider_if_needed()
        rider = self.orders.assign_order(order)
        if rider is None:
            self.orders.discard_order(order)
            raise ValueError("no rider is available to accept this order")

        restaurant_cell = point_to_cell(*order.restaurant_center)
        customer_cell = point_to_cell(*order.customer_center)
        print(f"Order {order.id} created.")
        print(
            f"  Restaurant: input {order.res_pos} -> grid cell {restaurant_cell}, "
            f"centre {order.restaurant_center}"
        )
        print(
            f"  Customer:   input {order.cus_pos} -> grid cell {customer_cell}, "
            f"centre {order.customer_center}"
        )
        if new_rider is not None:
            print(f"  New rider added: rider #{new_rider.rider_id}")
        else:
            print(f"  No new rider added (funds: {self.system.funds()})")
        print(f"  Assigned to rider #{rider.rider_id} (state: {rider.state_name})")

        route = self.planner.plan_route(rider.position, order.restaurant_center)
        route += self.planner.plan_route(
            order.restaurant_center, order.customer_center
        )[1:]
        distance = route_length(route)
        ticks = estimate_ticks(distance, rider.speed)
        print(f"  Rider speed: {rider.speed} units/tick")
        print(f"  Planned distance: {distance} units, estimated time: {ticks} tick(s)")
        print(
            self.display.format_route_summary(
                rider.rider_id, route, rider.speed, ticks
            )
        )
        print(self.display.render_map(self.system.riders(), [order], route))

    def cmd_status(self, _args: list[str]) -> None:
        """Print funds, rider count and each rider's state and orders."""
        print(
            self.display.format_status(
                self.system.funds(), self.system.current_tick(), self.system.riders()
            )
        )

    def cmd_orders(self, _args: list[str]) -> None:
        """Print the table of every order."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, _args: list[str]) -> None:
        """Print the recorded status-change log for every rider."""
        print(self.display.format_rider_logs(self.system.riders()))

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_positive_int(args, 1, 1, MAX_TICKS_PER_COMMAND)
        hired = self.system.advance_tick(count)
        print(
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick()}, "
            f"funds: {self.system.funds()}, riders: {len(self.system.riders())}"
        )
        for rider in hired:
            print(f"  New rider added: rider #{rider.rider_id}")

    def cmd_map(self, _args: list[str]) -> None:
        """Render the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders(), self.orders.all_orders()))

    def cmd_save(self, args: list[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save to '{path}': {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, _args: list[str]) -> None:
        """List previously entered commands with their numbers."""
        if not self.inputs.history:
            print("No command history yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, _args: list[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: list[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def configure_logging() -> None:
    """Send diagnostic log output to ``dispatch.log``."""
    logging.basicConfig(
        filename=LOG_FILE,
        filemode="a",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    configure_logging()
    try:
        app = DispatchApp()
    except Exception:  # noqa: BLE001
        LOGGER.exception("Failed to initialise system")
        print("Fatal error during startup; see dispatch.log.", file=sys.stderr)
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
