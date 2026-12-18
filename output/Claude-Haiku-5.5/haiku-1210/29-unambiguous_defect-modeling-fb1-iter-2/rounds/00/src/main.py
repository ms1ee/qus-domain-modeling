"""Command-line entry point for the food delivery dispatch simulator.

Run from the repository root with::

    python src/main.py [config.json]
"""

import logging
import os
import sys

from display import DisplayManager
from input_manager import InputError, InputManager
from system import DEFAULT_CONFIG, init_system

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
DEFAULT_STATE_PATH = os.path.join(BASE_DIR, "simulation_state.json")
MAX_TICKS_PER_COMMAND = 1000

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-800).
                            Without arguments you are prompted for the four values.
  status               (st) Show funds, riders and their orders.
  orders               (o)  Show every order with timing and rider details.
  riders               (r)  Show the event log of every rider.
  map                  (m)  Show the ASCII map of the grid.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (v)  Save configuration, riders and orders to JSON.
  history              Show command history. Use !! to repeat the last command, !N for entry N.
  help                 (h)  Show this help.
  quit                 (q)  Exit the program (also: exit).
"""


class Application:
    """Interactive command loop tying together the system and the display."""

    def __init__(self, system, input_manager=None):
        """Create the application.

        Args:
            system: A :class:`system.SystemManager` instance.
            input_manager: Optional :class:`input_manager.InputManager`.
        """
        self.system = system
        self.display = DisplayManager(system)
        self.inp = input_manager or InputManager()
        self._handlers = {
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

    def run(self):
        """Run the main loop until the system stops. Returns the exit code."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units). Type 'help'.")
        while self.system.is_running:
            raw = self.inp.read_line("dispatch> ")
            try:
                line = self.inp.resolve(raw)
                if not line.strip():
                    continue
                self.inp.record(line)
                command, args = self.inp.parse(line)
                if command is None:
                    continue
                self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except RuntimeError as exc:
                print(f"Error: {exc}")
            except Exception:  # keep the simulator alive on unexpected faults
                logger.exception("unexpected error while running command")
                print("An unexpected error occurred; the command was aborted.")
        print("Goodbye.")
        return 0

    # ----- command handlers -------------------------------------------
    def cmd_start(self, args):
        """Handle ``start``: create and assign an order."""
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            text = self.inp.read_line(
                "  restaurant_x restaurant_y customer_x customer_y > "
            )
            coords = self.inp.parse_coordinates(text.split())
        result = self.system.start_order(coords)
        print(self.display.assignment_report(result))

    def cmd_status(self, args):
        """Handle ``status``."""
        print(self.display.status_report())

    def cmd_orders(self, args):
        """Handle ``orders``."""
        print(self.display.orders_report())

    def cmd_riders(self, args):
        """Handle ``riders``."""
        print(self.display.riders_report())

    def cmd_map(self, args):
        """Handle ``map``."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance simulated time and report completions."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not a valid tick count.") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        completed = self.system.run_ticks(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}.")
        for order in completed:
            print(
                f"  Order #{order.id} delivered at tick {order.completion_time} "
                f"(time taken {order.time_taken}, rider {order.rider_id})."
            )
        problems = self.system.check_consistency()
        if problems:
            logger.warning("consistency problems: %s", problems)
            fixed = self.system.repair_state()
            print(f"Consistency check found {len(problems)} problem(s); repaired {fixed}.")

    def cmd_save(self, args):
        """Handle ``save [path]``."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"Could not save state to {path}: {exc}") from None
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Handle ``history``."""
        if not self.inp.command_history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inp.command_history, start=1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Handle ``help``."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle ``quit``/``exit``."""
        self.system.is_running = False


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list; the first item may be a config path.

    Returns:
        Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    logging.basicConfig(
        level=getattr(logging, level_name, logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = argv[0] if argv else DEFAULT_CONFIG_PATH
    if not os.path.exists(config_path):
        logger.warning("config %s missing, default parameters %s used", config_path, DEFAULT_CONFIG)
    system = init_system(config_path)
    try:
        return Application(system).run()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
