"""Command-line entry point for the Food Delivery Order Dispatch simulator."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Create an order: restaurant then customer coordinates (0-800).
                            Prompts for coordinates if omitted.
  status               (t) Show system funds, time and every rider's status.
  orders               (o) Show all orders with details.
  riders               (r) Show every rider status-change log entry.
  map                  (m) Show the ASCII map with riders and active orders.
  tick [n]             (k) Advance the simulation by n ticks (default 1).
  save [file]          (w) Save system state as JSON (default dispatch_state.json).
  history                  Show command history ('!!' repeats the last command).
  help                 (h) Show this help.
  quit / exit          (q) Exit the program.
"""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: Optional[str] = None,
                 inputs: Optional[InputManager] = None) -> None:
        """Initialise the system and the user-facing managers.

        Args:
            config_path: Optional path to a JSON configuration file.
            inputs: Optional input manager (injectable for tests).
        """
        self.system: SystemManager = init_system(config_path)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = inputs or InputManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    # ----- main loop --------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system is stopped."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_command()
                if not line:
                    continue
                self.execute(line)
            except (EOFError, KeyboardInterrupt):
                break
            except InputError as exc:
                print(f"Input error: {exc}")
            except (RuntimeError, ValueError) as exc:
                print(f"Operation failed: {exc}")
            except Exception as exc:  # error recovery path
                logger.exception("Unexpected error: %s", exc)
                print(f"Unexpected error: {exc}. Checking system state...")
                self._recover()
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run a single command line."""
        cmd, args = self.inputs.parse(line)
        if not cmd:
            return
        self._handlers[cmd](args)

    def _recover(self) -> None:
        """Report consistency problems after an unexpected error."""
        issues = self.system.check_consistency()
        if issues:
            for issue in issues:
                print(f"  consistency issue: {issue}")
        else:
            print("  System state is consistent.")

    # ----- command handlers -------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create and execute an order from user-supplied coordinates."""
        if args:
            tokens = args
        else:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = self.inputs.parse_coordinates(tokens)
        result = self.orders.process_order(coords)
        print(self.display.format_result(result))

    def cmd_status(self, args: List[str]) -> None:
        """Print the current system status."""
        print(self.display.format_status(self.system.status_snapshot()))
        for issue in self.system.check_consistency():
            print(f"Warning: {issue}")

    def cmd_orders(self, args: List[str]) -> None:
        """Print every order."""
        print(self.display.format_orders(OrderManager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's recorded status changes."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.format_map_report(self.system.riders,
                                             OrderManager.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError("Tick count must be an integer") from None
            if not 1 <= count <= 10000:
                raise InputError("Tick count must be between 1 and 10000")
        self.system.tick(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to JSON."""
        path = args[0] if args else "dispatch_state.json"
        self.system.save_state(path)
        print(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.inputs.history:
            print("No history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running = False
        globalvar.set_value("running", False)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="Path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        app = DispatchApp(config_path=options.config)
    except Exception as exc:
        logger.exception("Failed to initialise system: %s", exc)
        print(f"Initialisation failed: {exc}")
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
