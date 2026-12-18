"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` from the project root. Type ``help`` at the
prompt for the list of commands.
"""

import argparse
import logging
import os
import sys

import config
import globalvar
import persistence
from display import DisplayManager
from input_manager import InputError, InputManager
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Enter restaurant and customer coordinates (0-800),
                           assign the nearest rider and run until delivered.
  status [st]              Funds, rider count, rider states and order lists.
  orders [o]               Details of all orders.
  riders [r]               Status-change log for every rider.
  map [m]                  ASCII map with riders and active orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  save / load              Save or load state to the data file.
  history                  Show command history ('!!' repeats last, '!n' repeats n).
  help [h]                 Show this help.
  quit [q] / exit          Save state and exit."""


def setup_logging(log_file, debug):
    """Configure file logging for the application.

    Args:
        log_file: Path of the log file.
        debug: When True, log at DEBUG level.
    """
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        filename=log_file,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class DispatchApp:
    """Interactive command loop tying together all modules.

    Attributes:
        data_file: Path used for save/load and autosave on quit.
        display: DisplayManager instance.
        inputs: InputManager instance.
        manager: Active SystemManager.
    """

    def __init__(self, data_file, load_existing=False):
        """Create the application, optionally restoring saved state.

        Args:
            data_file: Path to the JSON state file.
            load_existing: If True and the file exists, restore from it.
        """
        self.data_file = data_file
        self.display = DisplayManager()
        self.inputs = InputManager(history_file=config.HISTORY_FILE)
        self.manager = None
        if load_existing and os.path.exists(data_file):
            try:
                self.manager = persistence.load_state(data_file)
                print(f"Loaded state from {data_file}")
            except Exception as exc:
                logger.exception("Failed to load state")
                print(f"Could not load saved state ({exc}); starting fresh.")
        if self.manager is None:
            self.manager = init_system()
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the running flag is cleared or input ends."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.manager.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.cmd_quit([])
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                command, args = self.inputs.parse_command(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.commands[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except (ValueError, RuntimeError) as exc:
                print(f"Simulation error: {exc}")
            except Exception:
                logger.exception("Unexpected error handling '%s'", line)
                print("Unexpected error; system state preserved. See the log file.")
        print("Goodbye.")

    def _prompt_for_coordinates(self):
        """Prompt the user for four coordinates and return the tokens."""
        text = self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        return text.split()

    def cmd_start(self, args):
        """Process a new order and show the route on the map."""
        tokens = args if args else self._prompt_for_coordinates()
        values = self.inputs.parse_coordinates(tokens)
        result = self.manager.process_order(values[:2], values[2:])
        order = result["order"]
        print(self.display.format_order_result(result))
        print(self.display.render_map(riders=[], orders=[order], route=order.route))

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.format_status(
            self.manager.funds, self.manager.riders,
            self.manager.order_manager.active_orders()))

    def cmd_orders(self, args):
        """Print the order table."""
        print(self.display.format_orders(self.manager.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Print the rider event log."""
        print(self.display.format_riders(self.manager.riders))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=self.manager.riders,
            orders=self.manager.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_count(args, default=1,
                                        maximum=config.MAX_MANUAL_TICKS)
        for _ in range(count):
            self.manager.tick()
        print(self.display.format_tick(self.manager.current_tick, self.manager.riders))

    def cmd_save(self, args):
        """Save the state to the data file."""
        persistence.save_state(self.data_file, self.manager)
        print(f"State saved to {self.data_file}")

    def cmd_load(self, args):
        """Load the state from the data file."""
        if not os.path.exists(self.data_file):
            raise InputError(f"No state file found at {self.data_file}")
        self.manager = persistence.load_state(self.data_file)
        print(f"State loaded from {self.data_file}")

    def cmd_history(self, args):
        """Print the command history."""
        print(self.display.format_history(self.inputs.history))

    def cmd_help(self, args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Save the state, stop the loop and exit."""
        self.manager.stop()
        try:
            persistence.save_state(self.data_file, self.manager)
            print(f"State saved to {self.data_file}")
        except OSError as exc:
            logger.error("Autosave failed: %s", exc)
            print(f"Warning: could not save state ({exc})")


def main(argv=None):
    """Parse arguments, configure the app and run the command loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--data", default=config.DATA_FILE,
                        help="JSON state file path")
    parser.add_argument("--config", default=config.CONFIG_FILE,
                        help="JSON configuration file path")
    parser.add_argument("--log", default=config.LOG_FILE,
                        help="Log file path")
    parser.add_argument("--load", action="store_true",
                        help="Restore state from the data file at start-up")
    parser.add_argument("--debug", action="store_true",
                        help="Enable debug logging")
    args = parser.parse_args(argv)

    setup_logging(args.log, args.debug)
    persistence.load_config(args.config)
    app = DispatchApp(args.data, load_existing=args.load)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
