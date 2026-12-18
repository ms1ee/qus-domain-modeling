"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with: ``python src/main.py``

Each iteration of the main loop is one simulated tick. A command is read,
executed, and then the simulation advances by one tick.
"""

import argparse
import logging
import os
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, apply_config, init_system, load_config

CONFIG_FILE = "dispatch_config.json"
LOG_FILE = "dispatch.log"
SNAPSHOT_FILE = "dispatch_snapshot.json"

logger = logging.getLogger("dispatch")


def setup_logging(log_file: str, debug: bool) -> None:
    """Configure logging to a file. Falls back to no output if the file is
    not writable so the CLI keeps working.
    """
    level = logging.DEBUG if debug else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        logging.basicConfig(filename=log_file, level=level, format=fmt)
    except OSError:
        logging.basicConfig(level=logging.CRITICAL)


class DispatchApp:
    """Interactive command loop that ties all modules together."""

    def __init__(
        self,
        config_path: Optional[str] = None,
        input_manager: Optional[InputManager] = None,
    ) -> None:
        """Initialise the system, optionally applying a configuration file.

        Args:
            config_path: Path to a JSON configuration file, or None.
            input_manager: Input handler (injectable for tests).
        """
        self.system: SystemManager = init_system()
        if config_path:
            data = load_config(config_path)
            try:
                apply_config(data.get("parameters", data))
            except ValueError as exc:
                print(f"Warning: ignoring invalid configuration: {exc}")
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = input_manager or InputManager()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the route."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return
        rx, ry, cx, cy = coords
        order = self.orders.create_order([rx, ry], [cx, cy])
        rider, added = self.orders.dispatch(order)
        print(self.display.render_order_confirmation(order, rider, added))
        print(self.display.render_route(rider, order))

    def cmd_status(self, _args: List[str]) -> None:
        """Show funds, rider states and the consistency check."""
        print(
            self.display.render_status(
                self.system.current_tick,
                self.system.funds,
                self.system.riders,
                self.system.consistency_issues(),
            )
        )

    def cmd_orders(self, _args: List[str]) -> None:
        """Show all orders with timing and efficiency details."""
        print(self.display.render_orders(self.orders.history()))

    def cmd_riders(self, _args: List[str]) -> None:
        """Show the event log of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.history(),
            )
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the simulation."""
        path = args[0] if args else SNAPSHOT_FILE
        try:
            self.system.save_snapshot(path)
            print(f"Snapshot saved to {path}")
        except OSError as exc:
            print(f"Error: could not save snapshot: {exc}")

    def cmd_history(self, _args: List[str]) -> None:
        """List previously entered commands."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for number, line in enumerate(self.inputs.history, start=1):
            print(f"{number:>4}  {line}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(DisplayManager.render_help())

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def execute(self, line: str) -> None:
        """Parse and run one command, reporting errors without crashing."""
        command, args = InputManager.parse(line)
        if not command:
            return
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for a list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            print(f"Error: {exc}")
        except RuntimeError as exc:
            print(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - keep the session alive
            logger.exception("unexpected error running '%s'", command)
            print("Unexpected internal error; the system state was preserved.")

    def run(self) -> int:
        """Run the simulation loop until the user quits or input ends.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running():
            line = self.inputs.read_line()
            if line is None:
                print()
                break
            if line:
                self.execute(line)
            if self.system.is_running():
                self.system.tick()
        return 0


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, set up logging and run the application."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator"
    )
    parser.add_argument(
        "--config", default=CONFIG_FILE,
        help="JSON file with system parameters (optional)",
    )
    parser.add_argument(
        "--log-file", default=LOG_FILE, help="log file path"
    )
    parser.add_argument(
        "--debug", action="store_true", help="enable debug logging"
    )
    args = parser.parse_args(argv)
    setup_logging(args.log_file, args.debug)
    config_path = args.config if os.path.exists(args.config) else None
    app = DispatchApp(config_path=config_path)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
