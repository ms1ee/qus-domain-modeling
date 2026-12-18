"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [config.json]

Each prompt is one simulated tick. Commands are described by the 'help'
command.
"""

from __future__ import annotations

import logging
import sys
import time
from typing import List, Optional

try:  # Enables line editing and arrow-key command history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - not available on all platforms
    pass

import globalvar
from config import DEFAULT_CONFIG_PATH
from display import DisplayManager
from input_manager import Command, InputError, InputManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = """
==========================================================
  Food Delivery Order Dispatch System (8x8 grid, 800x800)
  Type 'help' for commands, 'quit' to exit.
==========================================================
"""

HELP_TEXT = """Commands (shortcuts in brackets):
  start [rx ry cx cy] (s)  Create an order: restaurant then customer, 0-800.
                           Prompts for the numbers if they are omitted.
  status (st)              Funds, every rider's position, state and orders.
  orders (o)               All orders with start time, locations, distance,
                           time taken and assigned rider.
  riders (r)               Status change log of all riders.
  map (m)                  ASCII map with streets, riders and active orders.
  tick [n] (t)             Advance the simulation by n extra ticks (default 1).
  history (hist)           Show command history. Use !! or !n to re-run.
  help (h, ?)              Show this help.
  quit (q, exit)           Save state and exit.
Each prompt advances the simulation by one tick."""


def setup_logging(log_path: str) -> None:
    """Configure file logging; falls back to silence if the file is unusable.

    Args:
        log_path: Destination log file.
    """
    try:
        logging.basicConfig(
            filename=log_path,
            filemode="a",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.CRITICAL)


class DispatchApp:
    """Runs the interactive command loop."""

    def __init__(self, system: SystemManager,
                 input_manager: Optional[InputManager] = None) -> None:
        """Create the application.

        Args:
            system: The simulation system.
            input_manager: Optional input manager (a default one is created).
        """
        self.system = system
        self.inp = input_manager if input_manager is not None else InputManager()
        self.display = DisplayManager(system)

    def _advance(self, steps: int = 1) -> None:
        """Advance the simulation, pausing between ticks if configured."""
        for _ in range(steps):
            self.system.tick()
            if self.system.config.tick_duration > 0 and self.system.is_running:
                time.sleep(self.system.config.tick_duration)

    def execute(self, command: Command) -> None:
        """Run one parsed command.

        Args:
            command: The command to execute.
        """
        name = command.name
        if name == "start":
            coordinates: List[int] = list(command.arguments)
            if not coordinates:
                coordinates = self.inp.prompt_coordinates()
            if not coordinates:
                print("Order input cancelled.")
                return
            result = self.system.dispatch_order(coordinates)
            print(self.display.format_dispatch_result(result))
        elif name == "status":
            print(self.display.format_status())
        elif name == "orders":
            print(self.display.format_orders())
        elif name == "riders":
            print(self.display.format_rider_log())
        elif name == "map":
            print(self.display.render_map())
        elif name == "tick":
            steps = command.arguments[0] if command.arguments else 1
            self._advance(steps)
            print(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}.")
        elif name == "history":
            if not self.inp.command_history:
                print("No commands yet.")
            for index, text in enumerate(self.inp.command_history, start=1):
                print(f"{index:>4}  {text}")
        elif name == "help":
            print(HELP_TEXT)
        elif name == "quit":
            print("Saving state and exiting...")
            self.system.shutdown()

    def run(self) -> int:
        """Run the main loop until the user quits or input ends.

        Returns:
            Process exit code (0 on normal exit).
        """
        print(BANNER)
        while self.system.is_running:
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.shutdown()
                break
            try:
                command = self.inp.parse(line, self.system.current_tick)
                if command is not None:
                    self.execute(command)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:
                logger.exception("Unexpected error while running a command.")
                print("An unexpected error occurred. The system state was kept; "
                      "details were written to the log.")
            if self.system.is_running:
                self._advance(1)
        globalvar.set_value("is_running", False)
        self.system.save_state()
        self.system.config.save(self.system.config.file_path)
        print("Goodbye.")
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (excluding the program name). The first
            argument, if any, is the path of the configuration file.

    Returns:
        Process exit code.
    """
    args = list(argv) if argv is not None else sys.argv[1:]
    config_path = args[0] if args else DEFAULT_CONFIG_PATH
    system = init_system(config_path)
    setup_logging(system.config.log_path)
    logger.info("System started with %d rider(s).", len(system.riders))
    app = DispatchApp(system)
    try:
        return app.run()
    except Exception:
        logger.exception("Fatal error; attempting to save state.")
        system.save_state()
        print("A fatal error occurred. State was saved; see the log for details.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
