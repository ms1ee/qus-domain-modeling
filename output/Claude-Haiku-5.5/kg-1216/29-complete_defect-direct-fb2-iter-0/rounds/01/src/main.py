"""Command-line entry point for the food delivery dispatch simulator.

Run from the src directory (or with src on PYTHONPATH):
    python main.py

Each loop iteration reads one command, executes it and then advances the
simulation by one tick.
"""

import logging
import sys

import globalvar
from config_store import apply_config, save_state
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

CONFIG_PATH = "dispatch_config.json"
LOG_PATH = "dispatch.log"

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop wiring all managers together.

    Args:
        input_func: Function used to read a line (default: builtin input).
        output: Function used to print output (default: builtin print).
    """

    def __init__(self, input_func=input, output=print):
        self.input_func = input_func
        self.out = output
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.system = SystemManager()
        self.handlers = {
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
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the system is stopped."""
        init_system()
        applied = apply_config(CONFIG_PATH)
        if applied:
            logger.info("Applied %d parameters from %s", applied, CONFIG_PATH)
        self.inputs.enable_history()
        self.out("Food Delivery Dispatch Simulator")
        self.out(self.display.help_text())
        while self.system.is_running():
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("\nExiting.")
                self.system.stop()
                break
            try:
                self.handle_line(line)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Unexpected error while handling command")
                self.out(f"Unexpected error: {exc}. System state preserved.")
            if self.system.is_running():
                self.system.advance_tick()

    def handle_line(self, line):
        """Parse and execute a single command line.

        Args:
            line: Raw input line.
        """
        command, args = self.inputs.parse(line)
        if not command:
            return
        self.inputs.record(line)
        self.handlers[command](args)

    def cmd_start(self, args):
        """Handle 'start': submit an order and display the assigned route."""
        coords = self.inputs.parse_coordinates(args, self.input_func)
        raw_res = coords[0:2]
        raw_cus = coords[2:4]
        result = self.orders.submit_order(raw_res, raw_cus)
        self.out(self.display.format_submission(result, raw_res, raw_cus))
        riders = self.system.riders()
        route = (result["rider"].position, result["route"])
        self.out(self.display.render_map(
            riders=[result["rider"]], orders=[result["order"]], routes=[route]))

    def cmd_status(self, _args):
        """Handle 'status': show funds, riders and their orders."""
        self.out(self.display.format_status(self.system.snapshot()))

    def cmd_orders(self, _args):
        """Handle 'orders': list all orders with timing and assignment."""
        self.out(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, _args):
        """Handle 'riders': show the status-change log of every rider."""
        self.out(self.display.format_riders(self.system.riders()))

    def cmd_map(self, _args):
        """Handle 'map': show riders and active orders on the grid map."""
        self.out(self.display.render_map(
            riders=self.system.riders(),
            orders=self.orders.active_orders()))

    def cmd_tick(self, args):
        """Handle 'tick [n]': advance simulated time by n ticks."""
        count = self.inputs.parse_positive_int(args, default=1, maximum=1000)
        for _ in range(count):
            if not self.system.is_running():
                break
            self.system.advance_tick()
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.tick()}")

    def cmd_save(self, args):
        """Handle 'save [path]': persist the state to JSON."""
        path = args[0] if args else CONFIG_PATH
        try:
            save_state(path)
            self.out(f"State saved to {path}")
        except OSError as exc:
            self.out(f"Could not save state: {exc}")

    def cmd_history(self, _args):
        """Handle 'history': show the most recent commands."""
        recent = self.inputs.history[-20:]
        if not recent:
            self.out("No command history yet.")
            return
        for index, line in enumerate(recent, 1):
            self.out(f"  {index:>2}. {line}")

    def cmd_help(self, _args):
        """Handle 'help': print the command reference."""
        self.out(self.display.help_text())

    def cmd_quit(self, _args):
        """Handle 'quit'/'exit': stop the main loop."""
        self.out("Goodbye.")
        self.system.stop()


def setup_logging():
    """Configure file logging so the console stays clean."""
    try:
        logging.basicConfig(
            filename=LOG_PATH,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main():
    """Program entry point.

    Returns:
        Process exit code.
    """
    setup_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
