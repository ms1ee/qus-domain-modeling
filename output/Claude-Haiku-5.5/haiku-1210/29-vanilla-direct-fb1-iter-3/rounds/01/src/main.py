"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import os
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager, UnknownCommandError
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

DEFAULT_CONFIG_FILE = "config.json"
DEFAULT_STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]   Create an order (restaurant then customer, 0-800)
  status [st]               System funds, riders and their states
  orders [o]                Details for all orders
  riders [r]                Log of every rider status change
  map [m]                   ASCII map of riders, restaurants and customers
  tick [n] [t]              Advance the simulation by n ticks (default 1)
  save [path]               Save state to JSON (default dispatch_state.json)
  check                     Run system state consistency checks
  help [h, ?]               Show this help
  quit [exit, q]            Exit the program"""


class CommandRunner:
    """Executes parsed commands against the system manager."""

    def __init__(self, manager: SystemManager, inp: InputManager, disp: DisplayManager) -> None:
        """Bind the system, input and display components together."""
        self.manager = manager
        self.inp = inp
        self.disp = disp

    def run(self) -> None:
        """Run the interactive loop until quit or the running flag is cleared."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        globalvar.set_value("running", True)
        while globalvar.get_value("running"):
            line = self.inp.read_command()
            try:
                self.execute(line)
            except KeyboardInterrupt:
                raise
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Unexpected error while executing command")
                print(f"Unexpected error: {exc}. The system state is preserved.")

    def execute(self, line: str) -> None:
        """Parse and execute a single command line."""
        try:
            command, args = self.inp.parse_command(line)
        except UnknownCommandError as exc:
            print(f"Error: {exc}")
            return
        handler = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "check": self._cmd_check,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }.get(command)
        if handler is None:
            return  # blank line
        handler(args)

    def _cmd_start(self, args: List[str]) -> None:
        """Handle the ``start`` command."""
        if args:
            try:
                coords = self.inp.parse_coordinates(" ".join(args))
            except InputError as exc:
                print(f"Input error: {exc}")
                return
        else:
            coords = self.inp.prompt_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        try:
            result = self.manager.submit_order(*coords)
        except (TypeError, ValueError) as exc:
            print(f"Error: {exc}")
            return
        map_text = self.disp.render_map(
            self.manager.riders,
            self.manager.orders.all_orders(),
            route=result["route"] or None,
        )
        print(self.disp.format_submit_result(result, map_text))

    def _cmd_status(self, args: List[str]) -> None:
        """Handle the ``status`` command."""
        print(self.disp.format_status(self.manager))

    def _cmd_orders(self, args: List[str]) -> None:
        """Handle the ``orders`` command."""
        print(self.disp.format_orders(self.manager.orders.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Handle the ``riders`` command."""
        print(self.disp.format_rider_log(self.manager.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Handle the ``map`` command."""
        print(self.disp.render_map(self.manager.riders, self.manager.orders.all_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Handle the ``tick`` command."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Input error: tick count must be an integer")
                return
            if not 1 <= count <= 1000:
                print("Input error: tick count must be between 1 and 1000")
                return
        self.manager.run_ticks(count)
        print(f"Advanced {count} tick(s). Current time: {self.manager.current_time}")

    def _cmd_save(self, args: List[str]) -> None:
        """Handle the ``save`` command."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.manager.save_state(path)
            print(f"State saved to {path}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def _cmd_check(self, args: List[str]) -> None:
        """Handle the ``check`` command."""
        issues = self.manager.check_consistency()
        if not issues:
            print("System state is consistent.")
        else:
            print("Inconsistencies found:")
            for issue in issues:
                print(f"  - {issue}")

    def _cmd_help(self, args: List[str]) -> None:
        """Handle the ``help`` command."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Handle the ``quit`` command."""
        self.manager.stop()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Start the simulator.

    Args:
        argv: Optional command-line arguments; the first one may name a JSON
            configuration file. Defaults to ``config.json`` when present.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.DEBUG if "--debug" in args else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = [a for a in args if a != "--debug"]
    config_path = args[0] if args else (
        DEFAULT_CONFIG_FILE if os.path.exists(DEFAULT_CONFIG_FILE) else None
    )
    manager = init_system(config_path)
    runner = CommandRunner(manager, InputManager(), DisplayManager())
    try:
        runner.run()
    except KeyboardInterrupt:
        print("\nInterrupted. Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
