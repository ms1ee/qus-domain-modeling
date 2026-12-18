"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with::

    python -m src.main [config.json]

Every command that changes simulated state (``start``, ``tick``) advances
the simulation by one tick per unit of time. Other commands only read the
current state.
"""

import logging
import sys
from typing import List, Optional

try:
    from . import globalvar
    from .display_manager import DisplayManager
    from .input_manager import InputManager
    from .system import SystemManager
except ImportError:  # loaded as a top-level module
    import globalvar  # type: ignore
    from display_manager import DisplayManager  # type: ignore
    from input_manager import InputManager  # type: ignore
    from system import SystemManager  # type: ignore

CONFIG_FILE = "dispatch_config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order (restaurant and customer
                            coordinates, 0-800). Prompts if omitted.
  status               [st] Show funds, riders and consistency checks.
  orders               [o]  Show all orders with timing and distance.
  riders               [r]  Show the event log of every rider.
  map                  [m]  Show the ASCII map of the 8x8 grid.
  tick [n]             [t]  Advance the simulation by n ticks (default 1).
  history              [h]  Show command history.
  save [file]               Save state as JSON (default dispatch_state.json).
  help                 [?]  Show this help text.
  quit / exit          [q]  Leave the simulator.
"""


class DispatchApp:
    """Interactive application that ties input, system and display together.

    Attributes:
        system: The SystemManager holding the simulation state.
        display: The DisplayManager used for all text output.
        inputs: The InputManager used for prompts and parsing.
    """

    def __init__(self, config_path: Optional[str] = CONFIG_FILE) -> None:
        """Create the application and initialize the simulation.

        Args:
            config_path: Optional JSON configuration file path.
        """
        self.system = SystemManager(config_path)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.logger = logging.getLogger(__name__)

    def run(self) -> int:
        """Run the main loop until the user quits or input ends.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator (type 'help' for commands)")
        try:
            while globalvar.get_value("running"):
                line = self.inputs.read_line("dispatch> ")
                if not line:
                    continue
                self.execute(line)
        except (EOFError, KeyboardInterrupt):
            print()
        print("Goodbye.")
        return 0

    def execute(self, line: str) -> None:
        """Parse and execute one command line, reporting any errors.

        Args:
            line: Raw command text entered by the user.
        """
        try:
            name, args = self.inputs.parse_command(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        handler = getattr(self, f"_cmd_{name}")
        try:
            handler(args)
        except (EOFError, KeyboardInterrupt):
            raise
        except (ValueError, TypeError) as exc:
            print(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - keep the simulator alive
            self.logger.exception("Unexpected error while running '%s'", name)
            print("Unexpected internal error. The system state was preserved;"
                  " details were written to the log.")

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and advance one tick."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        result = self.system.start_order(coords[0:2], coords[2:4])
        print(self.display.render_start(
            result, self.system.riders, self.system.orders))
        self.system.tick()
        print(f"Time advanced to tick {self.system.tick_count}.")

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and "
                    f"{MAX_TICKS_PER_COMMAND}")
        self.system.advance(count)
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.tick_count}.")

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.funds,
            self.system.tick_count,
            self.system.riders,
            self.system.check_consistency(),
        ))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.render_orders(self.system.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the event log of every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the current ASCII map."""
        print(self.display.render_map(self.system.riders,
                                      self.system.orders))

    def _cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.inputs.history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def configure_logging() -> None:
    """Send detailed diagnostics to the log file."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list; the first item may be a config path.

    Returns:
        Process exit code.
    """
    configure_logging()
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else CONFIG_FILE
    app = DispatchApp(config_path)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
