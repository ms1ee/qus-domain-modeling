"""Command-line entry point for the food delivery dispatch simulator.

Run from the repository root with ``python src/main.py``. Logs are written
to ``dispatch.log`` so the console stays clean.
"""

import logging
import sys
from typing import Callable, Dict, List

from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system, load_config

LOG_FILE = "dispatch.log"
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"

logger = logging.getLogger(__name__)


class DispatchApp:
    """Interactive application loop: one simulated tick per command."""

    def __init__(self, config_path: str = CONFIG_FILE,
                 input_func: Callable[[str], str] = input):
        """Initialise global state, the system manager and the UI helpers.

        Args:
            config_path: Optional JSON configuration file.
            input_func: Line reader (injectable for testing).
        """
        init_system()
        self.manager = SystemManager(load_config(config_path))
        self.inp = InputManager(input_func)
        self.display = DisplayManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "help": self.cmd_help,
            "history": self.cmd_history,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until quit or end of input."""
        print(self.display.format_welcome())
        try:
            while self.manager.is_running():
                try:
                    command, args = self.inp.read_command()
                except EOFError:
                    print()
                    break
                except ValueError as exc:
                    print(f"Error: {exc}")
                    self._advance_time()
                    continue
                if command is None:
                    continue
                try:
                    self._handlers[command](args)
                except (ValueError, TypeError, KeyError, OSError) as exc:
                    print(f"Error: {exc}")
                except Exception:  # noqa: BLE001 - keep the session alive
                    logger.exception("Unexpected error handling command %r", command)
                    print("An unexpected internal error occurred; system state was preserved.")
                if not self.manager.is_running():
                    break
                self._advance_time()
        except KeyboardInterrupt:
            print("\nInterrupted.")
        print("Goodbye.")

    def _advance_time(self) -> None:
        """Advance the simulation by one tick (one loop iteration)."""
        self.manager.tick()

    def cmd_start(self, args: List[str]) -> None:
        """Create an order from inline or prompted coordinates and dispatch it."""
        if args:
            coords = InputManager.parse_coordinates(" ".join(args))
        else:
            coords = self.inp.read_order()
        result = self.manager.submit_order(coords[0:2], coords[2:4])
        order = result["order"]
        rider = result["rider"]
        print(self.display.format_start_summary(order, rider, result["new_rider"], result["eta"]))
        if rider is not None:
            print(self.display.render_map(
                riders=[rider],
                orders=[order],
                route=result["route"],
            ))

    def cmd_status(self, _args: List[str]) -> None:
        """Print funds, riders and their order lists."""
        print(self.display.format_status(self.manager.get_funds(), self.manager.riders()))

    def cmd_orders(self, _args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.format_orders(self.manager.order_manager.all_orders()))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print the status change log of every rider."""
        print(self.display.format_rider_log(self.manager.riders()))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.manager.order_manager.all_orders() if o.is_active]
        print(self.display.render_map(riders=self.manager.riders(), orders=active))

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else STATE_FILE
        self.manager.save_state(path)
        print(f"State saved to {path}.")

    def cmd_load(self, args: List[str]) -> None:
        """Load state from a JSON file."""
        path = args[0] if args else STATE_FILE
        self.manager.load_state(path)
        print(f"State loaded from {path}.")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(self.display.format_help())

    def cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        print(self.inp.show_history())

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.manager.stop()


def main() -> int:
    """Configure logging and run the application.

    Returns:
        Process exit status.
    """
    try:
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
