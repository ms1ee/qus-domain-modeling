"""Entry point of the food delivery dispatch simulator.

Run from the project root with::

    python src/main.py
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
from typing import Dict, List, Optional

from config import load_config, save_state
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

PROMPT = "dispatch> "
MAX_TICKS = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (n) Create an order; prompts for coordinates if omitted
  status               (s) Funds, riders and their current orders
  orders               (o) Details of every order
  riders               (r) Status-change log of every rider
  map                  (m) ASCII map of riders and orders
  tick [n]             (t) Advance the simulation by n ticks (default 1)
  check                (c) Run system consistency checks
  save                 (w) Save state to the JSON state file
  history              (hist) Show recent commands; '!!' repeats the last one
  help                 (h) Show this help
  quit / exit          (q/x) Leave the program
Coordinates are integers in the range 0-800."""


class Application:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: Optional[str], state_path: Optional[str] = None) -> None:
        """Load configuration, initialise the system and register commands.

        Args:
            config_path: Path to the JSON configuration file.
            state_path: Optional override for the state file location.
        """
        self.config: Dict = load_config(config_path)
        self.state_path: str = state_path or self.config["state_file"]
        self.system: SystemManager = init_system(self.config["initial_funds"])
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Loop
    # ------------------------------------------------------------------
    def run(self) -> int:
        """Run the interactive loop until the user quits.

        Returns:
            Process exit code.
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            self.handle_line(line)
        self.system.shutdown()
        return 0

    def handle_line(self, line: str) -> None:
        """Parse and execute one command line, reporting any error."""
        try:
            command = self.inputs.parse(line)
        except InputError as exc:
            print(f"Error: {exc}")
            return
        if command is None:
            return
        handler = self._handlers[command.name]
        try:
            handler(command.arguments)
        except InputError as exc:
            print(f"Error: {exc}")
        except Exception:
            logger.exception("Unexpected error while handling '%s'", command.name)
            print("Internal error occurred; the system state has been preserved.")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def _prompt_coordinates(self) -> List[int]:
        """Ask the user for the four order coordinates."""
        raw = input("Enter restaurant x y and customer x y (4 integers): ")
        return InputManager.parse_integers(raw.split())

    def cmd_start(self, args: List[int]) -> None:
        """Create an order and report the assignment and route."""
        values = list(args) if args else self._prompt_coordinates()
        rx, ry, cx, cy = InputManager.validate_coordinates(values)
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        print(f"Order #{order.id} created")
        print(f"  Restaurant: grid point {order.res_pos} (input ({rx},{ry}))")
        print(f"  Customer:   grid point {order.cus_pos} (input ({cx},{cy}))")
        print(f"  New rider added: {'yes' if result['new_rider_added'] else 'no'}")
        if rider is None:
            print("  No idle rider available; the order is queued.")
            print(self.display.render_map(self.system))
            return
        routes = [
            self.planner.plan((rider.x, rider.y), order.res_pos),
            self.planner.plan(order.res_pos, order.cus_pos),
        ]
        total = sum(route.length for route in routes)
        ticks = math.ceil(total / rider.speed) if rider.speed > 0 else 0
        print(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Route length: {total} units, estimated time: {ticks} ticks")
        print(self.display.render_map(self.system, routes))

    def cmd_status(self, _args: List[int]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(self.system))

    def cmd_orders(self, _args: List[int]) -> None:
        """Print all order details."""
        print(self.display.render_orders(self.system))

    def cmd_riders(self, _args: List[int]) -> None:
        """Print rider details and their status-change logs."""
        print(self.display.render_riders(self.system))

    def cmd_map(self, _args: List[int]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system))

    def cmd_tick(self, args: List[int]) -> None:
        """Advance the simulation clock."""
        ticks = args[0] if args else 1
        if not 1 <= ticks <= MAX_TICKS:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS}")
        for _ in range(ticks):
            self.system.tick()
        pending = len(self.system.order_manager.pending)
        print(f"Advanced {ticks} tick(s). Time is now {self.system.time}. "
              f"Pending orders: {pending}.")

    def cmd_check(self, _args: List[int]) -> None:
        """Run consistency checks and print the result."""
        problems = self.system.consistency_check()
        if not problems:
            print("System state is consistent.")
        else:
            print("Consistency problems found:")
            for problem in problems:
                print(f"  - {problem}")

    def cmd_save(self, _args: List[int]) -> None:
        """Persist the current state to the JSON state file."""
        try:
            save_state(self.system, self.state_path)
        except OSError as exc:
            print(f"Error: could not save state: {exc}")
            return
        print(f"State saved to {self.state_path}")

    def cmd_history(self, _args: List[int]) -> None:
        """Show the most recent commands."""
        history = self.inputs.command_history[-20:]
        if not history:
            print("No commands yet.")
            return
        for index, text in enumerate(history, start=1):
            print(f"  {index:>2}. {text}")

    def cmd_help(self, _args: List[int]) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: List[int]) -> None:
        """Stop the main loop."""
        print("Goodbye.")
        self.system.shutdown()


def main(argv: Optional[List[str]] = None) -> int:
    """Parse command-line options and run the application.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json",
                        help="path to the JSON configuration file")
    parser.add_argument("--state", default=None,
                        help="path of the JSON state file used by 'save'")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = Application(args.config, args.state)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
