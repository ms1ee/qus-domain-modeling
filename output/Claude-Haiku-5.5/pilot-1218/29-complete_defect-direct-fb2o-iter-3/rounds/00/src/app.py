"""Interactive command-line application: menu loop and command handlers."""

import logging

import globalvar
from display_manager import DisplayManager
from input_manager import InputError, InputManager
from system_manager import SystemManager

logger = logging.getLogger("dispatch.app")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Type 'quit' to exit."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Create an order: restaurant then customer coordinates (0-800).
  status               (u) Show system funds, riders and their states.
  orders               (o) Show all order details.
  riders               (r) Show every rider status change log entry.
  map                  (m) Show the ASCII map with riders and orders.
  tick [n]             (t) Advance simulated time by n ticks (default 1).
  save [path]          (v) Save the state to a JSON file.
  history              (y) Show command history.
  help                 (h) Show this help.
  quit | exit          (q/e) Exit the program.
History: !! repeats the last command, !n repeats history entry n."""


class App:
    """Runs the menu loop and dispatches commands to handlers."""

    def __init__(self, input_manager=None, system=None, display=None):
        """Create the application with optional injected collaborators."""
        self.input = input_manager or InputManager()
        self.system = system or SystemManager()
        self.display = display or DisplayManager()
        self.handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the main interactive loop until quit or end of input."""
        print(BANNER)
        while globalvar.get_value("system_running", True):
            try:
                line = self.input.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                self._cmd_quit([])
                break
            try:
                name, args = self.input.submit(line)
                if name is None:
                    continue
                self.handlers[name](args)
            except EOFError:
                self._cmd_quit([])
                break
            except KeyboardInterrupt:
                print()
                self._cmd_quit([])
                break
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # pylint: disable=broad-except
                logger.exception("Command failed")
                print(f"Unexpected error: {exc}. Attempting state recovery.")
                self._recover()

    def _recover(self):
        """Repair inconsistent state after an unexpected error."""
        try:
            repairs = self.system.check_consistency()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Consistency check failed")
            return
        for message in repairs:
            print(f"Recovered: {message}")

    def _cmd_start(self, args):
        """Handle ``start``: create and assign an order."""
        if not args:
            raw = self.input.read_line(
                "Enter restaurant x y and customer x y (0-800): "
            )
            args = raw.split()
        rx, ry, cx, cy = self.input.parse_coordinates(args)
        result = self.system.submit_order((rx, ry), (cx, cy))
        print(self.display.render_start_result(result))
        print(self.display.render_map(
            self.system.riders, self.system.orders, route=result["route"]
        ))

    def _cmd_status(self, _args):
        """Handle ``status``."""
        print(self.display.render_status(self.system))

    def _cmd_orders(self, _args):
        """Handle ``orders``."""
        print(self.display.render_orders(self.system.orders))

    def _cmd_riders(self, _args):
        """Handle ``riders``."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, _args):
        """Handle ``map``."""
        print(self.display.render_map(self.system.riders, self.system.orders))

    def _cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError("Tick count must be an integer.")
            if not 1 <= steps <= 1000:
                raise InputError("Tick count must be between 1 and 1000.")
        for _ in range(steps):
            riders_before = len(self.system.riders)
            completed = self.system.tick()
            now = self.system.tick_count
            if len(self.system.riders) > riders_before:
                new_rider = self.system.riders[-1]
                print(f"Tick {now}: new rider #{new_rider.rider_id} recruited.")
            for order in completed:
                print(
                    f"Tick {now}: order #{order.id} delivered by rider "
                    f"#{order.rider_id} (efficiency {order.efficiency()})."
                )
        print(f"Advanced {steps} tick(s). Current tick: {self.system.tick_count}.")

    def _cmd_save(self, args):
        """Handle ``save [path]``."""
        from config import DEFAULT_STATE_PATH  # local import keeps top clean
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save(path)
        except OSError as exc:
            print(f"Could not save state to {path}: {exc}")
            return
        print(f"State saved to {path}.")

    def _cmd_history(self, _args):
        """Handle ``history``."""
        if not self.input.history:
            print("No commands in history.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            print(f"  {index}: {entry}")

    def _cmd_help(self, _args):
        """Handle ``help``."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args):
        """Handle ``quit``/``exit``: stop the main loop."""
        globalvar.set_value("system_running", False)
        print("Shutting down the dispatch simulator. Goodbye.")
