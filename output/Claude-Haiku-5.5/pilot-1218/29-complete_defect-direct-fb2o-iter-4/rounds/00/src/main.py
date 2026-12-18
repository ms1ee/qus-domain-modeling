"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop processes one user command and then advances
the simulation by one tick. The ``tick`` command advances additional ticks.
"""

import logging
import sys
from typing import Callable, Dict, List

import config
import globalvar
import persistence
from display import DisplayManager
from input_manager import InputManager
from order_model import DispatchError
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Dispatch Simulator (8x8 grid, 800x800 units).\n"
    "Type 'help' for commands, 'quit' to exit."
)


class DispatchApp:
    """Interactive application that maps command names to handlers."""

    def __init__(self, input_fn: Callable[[str], str] = input) -> None:
        """Initialize the system and the user interface components.

        Args:
            input_fn: Function used to read input lines.
        """
        self.system: SystemManager = init_system()
        self.display = DisplayManager()
        self.inp = InputManager(config.settings["history_file"], input_fn)
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until quit, end of input or interrupt."""
        print(WELCOME)
        while self.system.running:
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            try:
                self.execute(line)
            except DispatchError as exc:
                print(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error while executing %r", line)
                print("Internal error: the command failed but system state was preserved. See dispatch.log.")
            if self.system.running:
                self._safe_tick()
        self._shutdown()

    def execute(self, line: str) -> None:
        """Parse and execute one command line.

        Args:
            line: Raw user input.

        Raises:
            DispatchError: For unknown commands or invalid arguments.
        """
        name, args = self.inp.parse_command(line)
        if name is None:
            return
        handler = self._commands.get(name)
        if handler is None:
            raise DispatchError(f"Unknown command '{name}'. Type 'help' for the command list.")
        handler(args)

    def _safe_tick(self) -> None:
        """Advance one tick, logging instead of crashing on failure."""
        try:
            self.system.tick()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Error during simulation tick; continuing")

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order and assign it to the best rider."""
        coords = self.inp.collect_coordinates(args)
        order, rider, new_rider = self.system.start_order(coords)
        print(self.display.render_start_summary(order, rider, new_rider))

    def _cmd_status(self, _args: List[str]) -> None:
        """Show funds, riders and active orders."""
        print(self.display.render_status(
            self.system.funds, self.system.riders, self.system.order_manager.active_orders()
        ))

    def _cmd_orders(self, _args: List[str]) -> None:
        """Show every order."""
        print(self.display.render_orders(self.system.order_manager.all_orders()))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Show the status-change history of every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders(),
        ))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inp.parse_ticks(args)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}.")

    def _cmd_help(self, _args: List[str]) -> None:
        """Show the command reference."""
        print(self.display.render_help())

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    def _shutdown(self) -> None:
        """Persist state and print a goodbye message."""
        persistence.save_state()
        self.inp.save_history()
        print("Goodbye. System state saved.")


def main() -> int:
    """Configure logging, load settings and run the application.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        filename=config.LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    persistence.load_config(config.CONFIG_FILE)
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
