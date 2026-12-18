"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import os
import sys
from typing import Callable, Dict, List

from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import Command, InputManager
from settings import get_param, load_config
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x,y and customer x,y, 0-800).
                       Prompts for the values if omitted.
  status               Show funds, tick, riders and their orders.
  orders               Show all orders with distance and time taken.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map.
  tick [n]             Advance the simulation by n ticks (default 1).
  history              Show command history.
  !n                   Re-run history entry n.
  help / ?             Show this help.
  quit / exit          Save state and exit.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick h=help q=quit e=exit"""


class Application:
    """Interactive application that dispatches user commands."""

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create the application.

        Args:
            reader: Function used to read input lines.
            writer: Function used to print output.
        """
        self.system = SystemManager()
        self.display = DisplayManager(self.system)
        self.inputs = InputManager(reader)
        self.write = writer
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the running state is cleared."""
        self.write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self.inputs.read_line("> ")
            except (EOFError, KeyboardInterrupt):
                self.write("")
                self.system.stop()
                break
            except ValueError as exc:
                self.write(f"Input error: {exc}")
                continue

            command = self.inputs.parse(line)
            if not command.name:
                continue
            self.dispatch(command)

    def dispatch(self, command: Command) -> None:
        """Execute one command, recovering from any error.

        Args:
            command: The parsed command.
        """
        handler = self.handlers.get(command.name)
        if handler is None:
            self.write(f"Unknown command '{command.name}'. Type 'help' for the list.")
            return
        try:
            handler(command.arguments)
        except ValueError as exc:
            self.write(f"Input error: {exc}")
        except Exception as exc:  # keep the simulator alive
            logger.exception("Command '%s' failed", command.name)
            self.write(f"Internal error: {exc}. The system state was preserved.")

    def cmd_start(self, args: List[str]) -> None:
        """Handle 'start': create an order and report the assignment."""
        if not args:
            args = [self.inputs.read_line(prompt) for prompt in (
                "Restaurant x: ", "Restaurant y: ", "Customer x: ", "Customer y: ")]
        rx, ry, cx, cy = InputManager.parse_coordinates(args)
        order, added = self.system.place_order((rx, ry), (cx, cy))
        if added:
            self.write(f"A new rider was added. Funds now {self.system.funds}.")
        else:
            self.write("No new rider was added.")
        self.write(self.display.render_assignment(order))

    def cmd_status(self, _args: List[str]) -> None:
        """Handle 'status'."""
        self.write(self.display.render_status())

    def cmd_orders(self, _args: List[str]) -> None:
        """Handle 'orders'."""
        self.write(self.display.render_orders())

    def cmd_riders(self, _args: List[str]) -> None:
        """Handle 'riders'."""
        self.write(self.display.render_rider_log())

    def cmd_map(self, _args: List[str]) -> None:
        """Handle 'map'."""
        self.write(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Handle 'tick [n]': advance the simulation."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        limit = int(get_param("max_tick_batch"))
        if not 1 <= count <= limit:
            raise ValueError(f"tick count must be between 1 and {limit}")
        for _ in range(count):
            completed = self.system.tick()
            for order in completed:
                self.write(f"Tick {self.system.current_tick}: order #{order.id} "
                           f"delivered (time taken {order.time_taken}, "
                           f"distance {order.distance}).")
        self.write(f"Now at tick {self.system.current_tick}; funds {self.system.funds}; "
                   f"riders {len(self.system.riders)}.")

    def cmd_history(self, _args: List[str]) -> None:
        """Handle 'history'."""
        if not self.inputs.history:
            self.write("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.write(f"{index:>4}  {entry}")

    def cmd_help(self, _args: List[str]) -> None:
        """Handle 'help'."""
        self.write(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Handle 'quit' and 'exit': save state and stop the loop."""
        self.system.stop()
        path = get_param("state_file")
        if not os.path.isabs(path):
            path = os.path.join(BASE_DIR, path)
        try:
            self.system.save_state(path)
            self.write(f"State saved to {path}.")
        except OSError as exc:
            self.write(f"Could not save state: {exc}")
        self.write("Goodbye.")


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_config(CONFIG_PATH)
    init_system()
    set_value("running_state", True)
    Application().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
