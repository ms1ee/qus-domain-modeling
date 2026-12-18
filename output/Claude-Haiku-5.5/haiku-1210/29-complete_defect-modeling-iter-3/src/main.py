"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

The main loop reads commands and dispatches them to the system. The
``start`` command assigns a new order and advances the simulation tick by
tick until all active orders are finished.
"""

import logging
import math
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import Command, InputManager
from path_planner import PathPlanner, to_grid_index
from system import SystemManager, init_system, load_config

LOG_FILE = "dispatch.log"
DEFAULT_CONFIG_PATH = "config.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x/y, customer x/y, 0-800).
                       Prompts for the coordinates when none are given.
  status               Show funds, riders and their current state.
  orders               Show details of all orders.
  riders               Show the status-change log of every rider.
  map                  Show the ASCII map with riders and active orders.
  history              Show previously entered commands.
  help                 Show this help text.
  quit / exit          Save state and exit.
Shortcuts: s, st, o, r, m, hi, h/?, q. Use !! to repeat the last command."""


def setup_logging() -> None:
    """Configure file logging; falls back to stderr when the file is unusable."""
    try:
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class Console:
    """Interactive console that dispatches user commands."""

    def __init__(
        self,
        manager: SystemManager,
        inputs: InputManager,
        display: DisplayManager,
        out: Callable[..., None] = print,
    ) -> None:
        """Create the console.

        Args:
            manager: The system manager.
            inputs: Input parser and history.
            display: Rendering helper.
            out: Output function (defaults to ``print``).
        """
        self.manager = manager
        self.inputs = inputs
        self.display = display
        self.planner = PathPlanner()
        self._out = out
        self._handlers: Dict[str, Callable[[Command], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("is_running", True):
            try:
                command = self.inputs.read_command()
            except EOFError:
                self._out("")
                self.cmd_quit(Command("quit"))
                break
            except KeyboardInterrupt:
                self._out("")
                self.cmd_quit(Command("quit"))
                break
            except ValueError as exc:
                self._out(f"Error: {exc}")
                continue
            try:
                self._handlers[command.name](command)
            except ValueError as exc:
                self._out(f"Error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the system alive
                logging.exception("Unexpected error while handling %s", command.name)
                self._out(f"Unexpected error: {exc}. System state has been preserved.")
        self._out("Goodbye.")

    def cmd_start(self, command: Command) -> None:
        """Create an order, assign it to a rider and simulate its delivery."""
        if command.arguments:
            values = InputManager.validate_coordinates(command.arguments)
        else:
            values = self.inputs.read_coordinates()
        restaurant_input = (values[0], values[1])
        customer_input = (values[2], values[3])

        order, rider, added = self.manager.submit_order(restaurant_input, customer_input)
        self._out(f"Order #{order.order_id} created at tick {order.start_time}.")
        self._out(
            f"  Restaurant: input {restaurant_input} -> grid cell "
            f"({to_grid_index(restaurant_input[0])}, {to_grid_index(restaurant_input[1])}) "
            f"centre {order.restaurant}"
        )
        self._out(
            f"  Customer  : input {customer_input} -> grid cell "
            f"({to_grid_index(customer_input[0])}, {to_grid_index(customer_input[1])}) "
            f"centre {order.customer}"
        )
        if added:
            new_rider = self.manager.riders[-1]
            self._out(f"New rider recruited: Rider #{new_rider.rider_id}.")
        if rider is None:
            self._out("No rider is available. The order has been queued.")
            return

        route_points = self.planner.plan_order_route(
            (rider.x, rider.y), order.restaurant, order.customer
        )
        distance = self.planner.path_length((rider.x, rider.y), route_points)
        estimated_ticks = math.ceil(distance / rider.speed) if distance else 0
        self._out(
            f"Assigned to Rider #{rider.rider_id} (speed {rider.speed} units/tick)."
        )
        self._out(
            f"Planned route: {distance:.0f} units, estimated {estimated_ticks} ticks."
        )
        route_nodes = [(rider.x, rider.y)] + route_points
        self._out(
            self.display.render_map(
                riders=[rider],
                markers=[(order.restaurant, "S"), (order.customer, "C")],
                route=route_nodes,
            )
        )

        ticks, completed = self.manager.run_until_done()
        for finished in completed:
            self._out(
                f"Order #{finished.order_id} delivered by Rider #{finished.rider_id} "
                f"at tick {finished.completion_time} (distance {finished.distance:.0f}, "
                f"time {finished.time_taken} ticks)."
            )
        if order.status == "completed":
            self._out(f"Order #{order.order_id} finished after {ticks} simulated ticks.")
        else:
            self._out(
                f"Order #{order.order_id} is still in progress; "
                "it will continue on later commands."
            )

    def cmd_status(self, command: Command) -> None:
        """Show the system status snapshot."""
        self._out(self.display.render_status(self.manager))

    def cmd_orders(self, command: Command) -> None:
        """Show all orders."""
        self._out(self.display.render_orders(self.manager.order_manager.orders))

    def cmd_riders(self, command: Command) -> None:
        """Show rider status-change logs."""
        self._out(self.display.render_rider_log(self.manager.riders))

    def cmd_map(self, command: Command) -> None:
        """Show the map with riders and active order locations."""
        markers: List = []
        for order in self.manager.order_manager.active_orders():
            markers.append((order.restaurant, "S"))
            markers.append((order.customer, "C"))
        self._out(self.display.render_map(riders=self.manager.riders, markers=markers))

    def cmd_history(self, command: Command) -> None:
        """Show the command history."""
        history = self.inputs.command_history
        if not history:
            self._out("No commands in history.")
            return
        for index, line in enumerate(history, start=1):
            self._out(f"{index:>4}  {line}")

    def cmd_help(self, command: Command) -> None:
        """Show help text."""
        self._out(HELP_TEXT)

    def cmd_quit(self, command: Command) -> None:
        """Save state and stop the main loop."""
        if self.manager.save_state():
            self._out("State saved.")
        self.manager.stop()
        globalvar.set_value("is_running", False)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        Process exit code.
    """
    arguments = sys.argv[1:] if argv is None else argv
    setup_logging()
    config_path = arguments[0] if arguments else DEFAULT_CONFIG_PATH
    config = load_config(config_path)
    manager = init_system(config)
    console = Console(manager, InputManager(), DisplayManager())
    console.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
