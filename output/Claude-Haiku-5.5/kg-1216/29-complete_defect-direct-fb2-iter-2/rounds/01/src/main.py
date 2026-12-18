"""Command-line entry point for the food delivery dispatch simulator.

Each command is handled by ``DispatchApp``. The simulated clock advances one
tick per ``tick`` command (or ``tick n``); every tick moves all riders and
attempts to assign pending orders.
"""

import logging
import os
import sys
from typing import Callable, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system, load_config

logger = logging.getLogger("dispatch")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DEFAULT_STATE_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] (s)  create an order; prompts for coordinates if omitted
  status (st)              system funds and rider snapshot
  orders (o)               details of all orders
  riders (r)               status-change log of all riders
  map (m)                  ASCII map of riders and active orders
  tick [n] (t)             advance the simulation by n ticks (default 1)
  save [file] (sv)         write system state to a JSON file
  history (hist)           show recent commands
  help (h, ?)              show this help
  quit / exit (q)          leave the program
Coordinates are integers in the range 0-800."""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(
        self,
        input_manager: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
        config_path: str = DEFAULT_CONFIG_PATH,
        output: Callable[..., None] = print,
    ) -> None:
        """Create the application.

        Args:
            input_manager: Command input handler.
            display: Output formatter.
            config_path: JSON configuration file path.
            output: Callable used to print responses.
        """
        self.inputs = input_manager or InputManager()
        self.display = display or DisplayManager()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.config_path = config_path
        self.out = output
        self._commands = {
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

    def start_up(self) -> None:
        """Initialise global state and load configuration if present."""
        init_system()
        if load_config(self.config_path):
            self.out(f"Configuration loaded from {self.config_path}")

    def dispatch(self, command: str, args: List[str]) -> None:
        """Route a parsed command to its handler.

        Args:
            command: Normalised command name.
            args: Command arguments.
        """
        handler = self._commands.get(command)
        if handler is None:
            self.out(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def run(self) -> None:
        """Run the main command loop until the running state is cleared."""
        self.start_up()
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", False):
            try:
                line = self.inputs.read_line("> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            command, args = InputManager.parse_command(line)
            if not command:
                continue
            try:
                self.dispatch(command, args)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Unexpected error handling '%s'", line)
                self.out(f"Unexpected error: {exc}. The system state was preserved.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and assign it to a rider.

        Args:
            args: Either empty (prompt mode) or four coordinates.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if args:
            coords = self.inputs.parse_order_args(args)
        else:
            coords = self.inputs.prompt_order_coordinates()
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        result = self.orders.submit(restaurant, customer)
        rider = result["rider"]
        route = rider.planned_route() if rider is not None else []
        self.out(
            self.display.format_start_result(
                result["order"],
                rider,
                result["new_rider"],
                route,
                self.system.funds,
                self.system.riders(),
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        self.out(self.display.format_status(self.system.snapshot()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details of all orders."""
        self.out(self.display.format_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log of every rider."""
        self.out(self.display.format_rider_log(self.system.riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self.out(
            self.display.render_map(
                riders=self.system.riders(),
                orders=self.orders.active_orders(),
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (default 1).

        Raises:
            ValueError: If the tick count is invalid.
        """
        count = 1
        if args:
            count = InputManager.parse_int(args[0], "tick count")
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        delivered = len(globalvar.get_value("order_history", []))
        busy = sum(1 for rider in self.system.riders() if rider.state != 0)
        self.out(
            f"Advanced {count} tick(s). Now at tick {globalvar.get_value('tick', 0)}. "
            f"Busy riders: {busy}/{len(self.system.riders())}. "
            f"Pending orders: {len(globalvar.get_value('pending_orders', []))}. "
            f"Delivered orders: {delivered}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.out(f"Could not save state to {path}: {exc}")
            return
        self.out(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the most recent commands entered."""
        recent = self.inputs.history[-20:]
        if not recent:
            self.out("No command history yet.")
            return
        start_index = len(self.inputs.history) - len(recent) + 1
        for offset, entry in enumerate(recent):
            self.out(f"{start_index + offset:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def configure_logging() -> None:
    """Configure logging to stderr; level may be set with DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    configure_logging()
    app = DispatchApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
