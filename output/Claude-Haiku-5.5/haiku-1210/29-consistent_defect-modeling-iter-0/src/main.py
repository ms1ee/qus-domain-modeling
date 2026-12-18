"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop represents one unit of time (a tick): the
user command is processed, then the simulation advances by one tick.
"""

from __future__ import annotations

import logging
import math
import sys
from typing import Callable, List, Optional, Sequence

from config import Config, load_config
from display import DisplayManager
from globalvar import get_value
from input_manager import Command, CommandError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "state.json"
DEFAULT_CONFIG_FILE = "config.json"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [n]  Place an order: restaurant then customer (0-1000).
                           Prompts for the four numbers when none are given.
  status [s]               Funds, rider count, and each rider's status.
  orders [o]               All orders with time, distance and rider.
  riders [r]               Status change history for every rider.
  map [m]                  ASCII map with riders and active orders.
  tick [t] [n]             Advance the simulation by n ticks (default 1).
  save [w] [file]          Save a JSON snapshot (default state.json).
  history                  Show previously entered commands ('!!' repeats last).
  help [h, ?]              Show this help.
  quit [q, exit]           Exit the program.
Every loop iteration also advances the simulation by one tick."""


class Application:
    """Wires together the managers and runs the interactive loop."""

    def __init__(self, config: Config,
                 input_func: Callable[[str], str] = input,
                 output: Callable[[str], None] = print,
                 state_path: str = DEFAULT_STATE_FILE) -> None:
        """Initialise the system and its managers.

        Args:
            config: Configuration to use.
            input_func: Function used to read a line from the user.
            output: Function used to print text.
            state_path: Default file used by the ``save`` command.
        """
        self.config = config
        self.system: SystemManager = init_system(config)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.input_func = input_func
        self.out = output
        self.state_path = state_path
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> int:
        """Run the main loop until the user quits or input ends.

        Returns:
            Process exit code (0 on normal exit).
        """
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func(f"[tick {self.system.current_tick}] > ")
            except EOFError:
                self.out("")
                break
            except KeyboardInterrupt:
                self.out("\nInterrupted. Exiting.")
                break
            self._safe_execute(line)
            self._safe_advance()
        return 0

    def _safe_execute(self, line: str) -> None:
        """Execute one command, reporting errors without stopping."""
        try:
            command = self.inputs.parse(line)
            self._handlers[command.name](command)
        except CommandError as exc:
            self.out(f"Error: {exc}")
        except Exception as exc:  # noqa: BLE001 - keep the program alive
            logger.exception("Unexpected failure while executing command")
            self.out(f"Internal error: {exc}. Continuing with recovered state.")
            self._recover()

    def _safe_advance(self) -> None:
        """Advance one tick, recovering from unexpected failures."""
        try:
            self.advance()
        except Exception:  # noqa: BLE001 - recovery path
            logger.exception("Simulation tick failed")
            self._recover()

    def advance(self) -> None:
        """Simulate one tick and print the resulting events."""
        for event in self.system.step():
            self.out(event)
        for order, rider, recruited in self.orders.process_pending():
            note = " (new rider recruited)" if recruited else ""
            self.out(f"tick {self.system.current_tick}: order #{order.id} "
                     f"assigned to rider #{rider.rider_id}{note}")

    def _recover(self) -> None:
        """Re-synchronise rider states with their order lists."""
        for rider in self.system.riders():
            try:
                rider.sync_state()
            except Exception:  # noqa: BLE001
                logger.exception("Could not resynchronise rider %s",
                                 rider.rider_id)

    def dispatch(self, command: Command) -> None:
        """Run the handler for a parsed command."""
        self._handlers[command.name](command)

    def _prompt_coordinates(self) -> List[int]:
        """Ask the user for the four order coordinates."""
        raw = self.input_func(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        tokens = raw.split()
        if len(tokens) != 4:
            raise CommandError("expected exactly 4 integers")
        return [InputManager.parse_int(t) for t in tokens]

    def _cmd_start(self, command: Command) -> None:
        """Create an order, assign it and show the planned route."""
        values = list(command.arguments) or self._prompt_coordinates()
        values = InputManager.validate_coordinates(values)
        order = self.orders.create_order((values[0], values[1]),
                                         (values[2], values[3]))
        results = self.orders.process_pending()
        mine = [item for item in results if item[0] is order]
        if not mine:
            self.out(self.display.start_report(
                order, None, False, [], self.system.funds, ""))
            return
        _, rider, recruited = mine[0]
        route = self.planner.plan_route(
            rider.position, [order.restaurant_pos, order.customer_pos])
        route_points = [rider.position] + [c.as_tuple() for c in route]
        active = self.orders.orders
        map_text = self.display.render_map(self.system.riders(), active,
                                           route_points)
        self.out(self.display.start_report(
            order, rider, recruited, route, self.system.funds, map_text))

    def _cmd_status(self, command: Command) -> None:
        """Print the system snapshot."""
        self.out(self.display.status_report(self.system, self.system.riders()))

    def _cmd_orders(self, command: Command) -> None:
        """Print the order table."""
        self.out(self.display.orders_report(self.orders.orders))

    def _cmd_riders(self, command: Command) -> None:
        """Print the rider status change history."""
        self.out(self.display.riders_report(self.system.riders()))

    def _cmd_map(self, command: Command) -> None:
        """Print the ASCII map."""
        self.out(self.display.render_map(self.system.riders(),
                                         self.orders.orders))

    def _cmd_tick(self, command: Command) -> None:
        """Advance the simulation by the requested number of ticks."""
        count = command.arguments[0] if command.arguments else 1
        for _ in range(count):
            self.advance()

    def _cmd_save(self, command: Command) -> None:
        """Save the system snapshot to a JSON file."""
        path = command.text_args[0] if command.text_args else self.state_path
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise CommandError(f"could not save to {path}: {exc}") from exc
        self.out(f"State saved to {path}.")

    def _cmd_history(self, command: Command) -> None:
        """Print the command history."""
        if not self.inputs.command_history:
            self.out("No commands yet.")
            return
        for index, text in enumerate(self.inputs.command_history, start=1):
            self.out(f"{index:>4}  {text}")

    def _cmd_help(self, command: Command) -> None:
        """Print the help text."""
        self.out(HELP_TEXT)

    def _cmd_quit(self, command: Command) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments without the program name. The first
            argument, when present, is the JSON configuration file path.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config_path = args[0] if args else DEFAULT_CONFIG_FILE
    config = load_config(config_path)
    app = Application(config)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
