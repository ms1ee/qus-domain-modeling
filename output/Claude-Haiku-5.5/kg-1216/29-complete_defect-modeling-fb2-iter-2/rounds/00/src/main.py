"""Command-line entry point of the Food Delivery Order Dispatch System.

Run with ``python src/main.py [--config path/to/config.json]``.
"""

import json
import logging
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence, Tuple

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import config  # noqa: E402
import persistence  # noqa: E402
from config import CONFIG  # noqa: E402
from display_manager import DisplayManager  # noqa: E402
from input_manager import Command, InputError, InputManager  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

DEFAULT_CONFIG_PATH = "config.json"


class Application:
    """Interactive command loop that connects input, system and display.

    Attributes:
        system: The :class:`SystemManager` being driven.
        input_manager: Command reader and parser.
        display: Text renderer.
    """

    def __init__(self, system: SystemManager, input_manager: InputManager,
                 display: DisplayManager) -> None:
        """Create the application.

        Args:
            system: Initialised system manager.
            input_manager: Input manager instance.
            display: Display manager instance.
        """
        self.system = system
        self.input_manager = input_manager
        self.display = display
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "tick": self._cmd_tick,
            "map": self._cmd_map,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the system stops running."""
        print(self.display.banner())
        while self.system.running_state:
            try:
                line = self.input_manager.read_line()
                command = self.input_manager.parse(line)
                if command is None:
                    continue
                self.execute(command)
            except (EOFError, KeyboardInterrupt):
                print("\nInput closed. Exiting.")
                self.system.running_state = False
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.exception("Unexpected error while executing command")
                print(f"Unexpected error: {exc}. The system state is preserved; "
                      "please try again.")
        self.shutdown()

    def execute(self, command: Command) -> None:
        """Dispatch a parsed command to its handler.

        Args:
            command: The command to execute.

        Raises:
            InputError: If the command name is unknown.
        """
        handler = self._handlers.get(command.name)
        if handler is None:
            raise InputError(f"Unknown command '{command.name}'. Type 'help'.")
        handler(command.arguments)

    def shutdown(self) -> None:
        """Save the system snapshot and print a farewell message."""
        path = str(CONFIG["state_file"])
        data = self.system.snapshot()
        data["config"] = dict(CONFIG)
        try:
            persistence.save_snapshot(path, data)
            print(f"State saved to {path}.")
        except OSError as exc:
            logger.error("Could not save snapshot: %s", exc)
            print(f"Warning: could not save state to {path}: {exc}")
        print("Goodbye.")

    def _cmd_start(self, args: List[str]) -> None:
        """Place an order and show the assignment and route map."""
        if not args:
            print("Enter four integers: restaurant_x restaurant_y "
                  "customer_x customer_y (0-800)")
            args = self.input_manager.read_line("start> ").split()
        coords = self.input_manager.parse_coordinates(args)
        restaurant: Tuple[int, int] = (coords[0], coords[1])
        customer: Tuple[int, int] = (coords[2], coords[3])

        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        new_ids = [r.rider_id for r in result["new_riders"]]
        manager = self.system.order_manager

        if rider is None:
            print(self.display.format_order_received(order, None, new_ids, 0.0, 0))
            return

        points, distance, ticks = manager.estimate_route(rider, order)
        print(self.display.format_order_received(order, rider, new_ids,
                                                 distance, ticks))
        route = [(rider.x, rider.y)] + points
        markers = [("S", order.res_pos), ("C", order.cus_pos)]
        print(self.display.render_map(self.system.riders, markers=markers,
                                      route=route))

    def _cmd_status(self, _args: List[str]) -> None:
        """Print funds, tick and all rider details."""
        print(self.display.format_status(self.system.funds,
                                         self.system.current_tick,
                                         self.system.riders))

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print details for all orders."""
        print(self.display.format_orders(self.system.order_manager.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print the status change records of all riders."""
        print(self.display.format_rider_logs(self.system.riders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise InputError(f"Tick count '{args[0]}' is not an integer.") from exc
        limit = int(CONFIG["max_ticks_per_command"])
        if not 1 <= count <= limit:
            raise InputError(f"Tick count must be between 1 and {limit}.")
        for _ in range(count):
            self.system.tick()
        active = len(self.system.order_manager.active_orders())
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
              f"Active orders: {active}.")

    def _cmd_map(self, _args: List[str]) -> None:
        """Render the map with riders and active order locations."""
        markers: List[Tuple[str, Tuple[int, int]]] = []
        for order in self.system.order_manager.active_orders():
            markers.append(("S", order.res_pos))
            markers.append(("C", order.cus_pos))
        print(self.display.render_map(self.system.riders, markers=markers))

    def _cmd_history(self, _args: List[str]) -> None:
        """Print the most recent commands."""
        history = self.input_manager.command_history[-20:]
        if not history:
            print("No commands in history yet.")
            return
        for index, line in enumerate(history, start=max(1, len(
                self.input_manager.command_history) - len(history) + 1)):
            print(f"  {index:>4}  {line}")

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(self.display.format_help())

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running_state = False


def _parse_argv(argv: Sequence[str]) -> str:
    """Return the configuration file path from command-line arguments."""
    config_path = DEFAULT_CONFIG_PATH
    args = list(argv)
    index = 0
    while index < len(args):
        if args[index] == "--config" and index + 1 < len(args):
            config_path = args[index + 1]
            index += 2
        else:
            index += 1
    return config_path


def _setup_logging() -> None:
    """Configure file logging according to the configuration."""
    level_name = str(CONFIG["log_level"]).upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        filename=str(CONFIG["log_file"]),
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Start the dispatch simulator.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    config_path = _parse_argv(arguments)
    try:
        config.load_config(config_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Warning: could not load configuration ({exc}); using defaults.")
    _setup_logging()

    system = init_system()
    app = Application(system, InputManager(), DisplayManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
