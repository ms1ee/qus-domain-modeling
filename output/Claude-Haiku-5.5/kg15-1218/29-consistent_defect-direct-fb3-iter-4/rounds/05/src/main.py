"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config.json]``. Each tick of simulated time
is advanced with the ``tick [n]`` command.
"""

import logging
import math
import os
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import DEFAULT_SAVE_PATH, SystemManager, init_system, load_config

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000).
  status               Show funds and all riders.
  orders               Show all orders.
  riders               Show every rider status change log.
  map                  Show the ASCII map of riders and orders.
  tick [n]             Advance simulated time by n ticks (default 1).
  save [path]          Save state to a JSON file.
  history              Show command history.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: !! repeats last command, !n repeats history entry n."""


class Simulator:
    """Wires together the managers and executes user commands."""

    def __init__(self, inputs: Optional[InputManager] = None) -> None:
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inputs = inputs or InputManager()
        self._commands: Dict[str, Callable[[List[str]], str]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": lambda _args: self.inputs.show_history(),
            "help": lambda _args: HELP_TEXT,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def execute(self, name: str, args: List[str]) -> str:
        """Run a parsed command and return its output.

        Args:
            name: Command name.
            args: Argument tokens.

        Raises:
            InputError: If the command is unknown.
        """
        handler = self._commands.get(name)
        if handler is None:
            raise InputError(f"unknown command '{name}', type 'help' for the list")
        return handler(args)

    def cmd_start(self, args: List[str]) -> str:
        """Create an order, assign a rider and show the route.

        Args:
            args: Optional four coordinates; prompted if omitted.

        Returns:
            Order summary with the route map.
        """
        tokens = args
        if not tokens:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = self.inputs.parse_coordinates(tokens)
        order = self.orders.create_order(values[0:2], values[2:4])
        recruited, rider = self.orders.dispatch(order)
        route = self.planner.plan_route(rider.location, order.res_pos, order.cus_pos)
        total = self.planner.route_distance(route)
        est_ticks = math.ceil(total / rider.speed) if rider.speed else 0
        lines = [
            f"Order #{order.id} created at tick {order.created_tick}.",
            f"Restaurant grid origin: ({order.res_pos[0]}, {order.res_pos[1]})",
            f"Customer grid origin: ({order.cus_pos[0]}, {order.cus_pos[1]})",
            f"New rider added: {'yes, Rider #' + str(rider.rider_id) if recruited else 'no'}",
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y})",
            f"Speed: {rider.speed} units/tick, route length {total} units, "
            f"estimated time {est_ticks} ticks",
            f"Funds: {self.system.funds}",
            "Route map:",
            self.display.render_map(self.system.riders, [order], route),
        ]
        return "\n".join(lines)

    def cmd_status(self, _args: List[str]) -> str:
        """Show system funds and all riders."""
        return self.display.render_status(self.system.funds, self.system.riders)

    def cmd_orders(self, _args: List[str]) -> str:
        """Show all orders."""
        return self.display.render_orders(self.orders.orders)

    def cmd_riders(self, _args: List[str]) -> str:
        """Show every rider status change record."""
        return self.display.render_rider_log(self.system.riders)

    def cmd_map(self, _args: List[str]) -> str:
        """Show the ASCII map."""
        return self.display.render_map(self.system.riders, self.orders.orders)

    def cmd_tick(self, args: List[str]) -> str:
        """Advance simulated time.

        Args:
            args: Optional number of ticks (1-10000).

        Returns:
            Summary of the simulation step.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise InputError("tick count must be between 1 and 10000")
        self.system.advance(count)
        return (
            f"Advanced {count} tick(s). Current tick: {self.system.tick}. "
            f"Completed orders: {len(self.orders.completed_orders())}."
        )

    def cmd_save(self, args: List[str]) -> str:
        """Save the state to a JSON file.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            written = self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not save state: {exc}") from None
        return f"State saved to {written}."

    def cmd_quit(self, _args: List[str]) -> str:
        """Stop the main loop."""
        self.system.stop()
        return "Goodbye."


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Command-line arguments (optional config path).

    Returns:
        Process exit code.
    """
    level_name = os.environ.get("DISPATCH_LOG", "WARNING").upper()
    logging.basicConfig(
        level=getattr(logging, level_name, logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else "config.json"
    load_config(config_path)
    init_system()

    simulator = Simulator()
    print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
    while globalvar.get_value("running", False):
        try:
            line = simulator.inputs.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except InputError as exc:
            print(f"Error: {exc}")
            continue
        if not line:
            continue
        try:
            name, command_args = simulator.inputs.parse_command(line)
            output = simulator.execute(name, command_args)
        except InputError as exc:
            print(f"Error: {exc}")
        except Exception:  # pylint: disable=broad-except
            logger.exception("unexpected failure while executing '%s'", line)
            print("Error: an unexpected problem occurred; the system state was preserved.")
        else:
            print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
