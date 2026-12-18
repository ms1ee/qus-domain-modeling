"""Command parsing, input validation, history and the interactive loop."""

import logging
import re

from display_manager import DisplayManager
from order_model import CoordinateError, validate_coordinate

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant and customer coordinates 0-800)
  status  (s)          Show funds, riders and their status
  orders  (o)          Show all orders with timing and rider details
  riders  (r)          Show every rider status-change record
  map     (m)          Show the ASCII map with riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  history (hist)       Show command history
  !! / !N              Repeat the last command / command number N
  save [file]          Save state to JSON
  load [file]          Load state from JSON
  help (h, ?)          Show this help
  quit / exit (q, x)   Exit the program"""

ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}


class InputError(Exception):
    """Raised for invalid user input."""


class InputManager:
    """Reads user commands and dispatches them to the system."""

    COORD_LABELS = ("restaurant_x", "restaurant_y",
                    "customer_x", "customer_y")

    def __init__(self, system, display=None, reader=input, writer=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager used to format output.
            reader: Callable used to read a line (default ``input``).
            writer: Callable used to print output (default ``print``).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.reader = reader
        self.writer = writer
        self.history = []

    # ----- parsing ---------------------------------------------------------
    @classmethod
    def parse_coordinates(cls, text):
        """Parse four integer coordinates separated by spaces or commas.

        Raises:
            InputError: On wrong count, non-integer or out-of-range values.
        """
        parts = [p for p in re.split(r"[\s,]+", text.strip()) if p]
        if len(parts) != 4:
            raise InputError(
                "expected 4 integers (restaurant_x restaurant_y "
                f"customer_x customer_y), got {len(parts)}"
            )
        values = []
        for label, part in zip(cls.COORD_LABELS, parts):
            try:
                value = int(part)
            except ValueError:
                raise InputError(
                    f"{label} must be an integer, got '{part}'"
                ) from None
            try:
                validate_coordinate(value, label)
            except CoordinateError as exc:
                raise InputError(str(exc)) from None
            values.append(value)
        return values

    def _resolve_history(self, line):
        """Expand '!!' and '!N' shortcuts into the stored command."""
        if line == "!!":
            if not self.history:
                raise InputError("no previous command in history")
            return self.history[-1]
        if line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.history):
                raise InputError(f"no history entry {index}")
            return self.history[index - 1]
        raise InputError(f"unknown history shortcut '{line}'")

    # ----- dispatch --------------------------------------------------------
    def execute(self, line):
        """Execute one command line.

        Returns:
            False if the program should exit, True otherwise.
        """
        line = line.strip()
        if not line:
            return True
        try:
            if line.startswith("!"):
                line = self._resolve_history(line)
        except InputError as exc:
            self.writer(f"Error: {exc}")
            return True
        self.history.append(line)

        parts = line.split(None, 1)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""
        command = ALIASES.get(command, command)
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        handler = handlers.get(command)
        if handler is None:
            self.writer(f"Unknown command '{command}'. Type 'help' for a list.")
            return True
        try:
            result = handler(argument)
        except InputError as exc:
            self.writer(f"Error: {exc}")
            return True
        return result is not False

    def run(self):
        """Run the interactive loop until the user quits."""
        self._enable_readline()
        self.writer("Food Delivery Dispatch Simulator. "
                    "Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.writer("")
                break
            try:
                if not self.execute(line):
                    break
            except Exception as exc:  # keep the session alive
                logger.exception("Unexpected error executing %r", line)
                self.writer(f"Unexpected error: {exc}. "
                            "System state preserved; please try again.")
        self.system.stop()
        self.writer("Goodbye.")

    @staticmethod
    def _enable_readline():
        """Enable arrow-key editing and in-session history when available."""
        try:
            import readline  # noqa: F401  (side effect: line editing)
        except ImportError:
            pass

    # ----- command handlers ------------------------------------------------
    def cmd_start(self, argument):
        """Create an order, dispatch it and show the route map."""
        text = argument or self.reader(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        coords = self.parse_coordinates(text)
        result = self.system.submit_order((coords[0], coords[1]),
                                          (coords[2], coords[3]))
        self.writer(self.display.render_start_summary(result))
        if result["route"] is not None:
            self.writer(self.display.render_map(
                riders=self.system.riders,
                orders=self.system.active_orders(),
                route=result["route"],
            ))
        return None

    def cmd_status(self, _argument):
        """Show a snapshot of the simulation state."""
        self.writer(self.display.render_status(self.system))
        issues = self.system.verify_state()
        if issues:
            self.writer("Consistency issues: " + "; ".join(issues))
        else:
            self.writer("State consistency: OK")
        return None

    def cmd_orders(self, _argument):
        """Show details for every order."""
        self.writer(self.display.render_orders(self.system.all_orders()))
        return None

    def cmd_riders(self, _argument):
        """Show the status-change log of every rider."""
        self.writer(self.display.render_rider_log(self.system.riders))
        return None

    def cmd_map(self, _argument):
        """Show the ASCII map with riders and active orders."""
        self.writer(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.active_orders(),
        ))
        return None

    def cmd_tick(self, argument):
        """Advance the simulation clock."""
        count = 1
        if argument:
            if not argument.lstrip("-").isdigit():
                raise InputError("tick count must be a positive integer")
            count = int(argument)
        if not 1 <= count <= 10000:
            raise InputError("tick count must be between 1 and 10000")
        self.system.tick(count)
        self.writer(f"Advanced {count} tick(s). Time={self.system.time}, "
                    f"completed orders={len(self.system.completed_orders())}, "
                    f"pending orders={len(self.system.pending_orders())}.")
        return None

    def cmd_history(self, _argument):
        """List previously entered commands."""
        if not self.history:
            self.writer("History is empty.")
            return None
        for index, entry in enumerate(self.history, start=1):
            self.writer(f"{index:>4}  {entry}")
        return None

    def cmd_help(self, _argument):
        """Print the command reference."""
        self.writer(HELP_TEXT)
        return None

    def cmd_save(self, argument):
        """Persist the system state to a JSON file."""
        try:
            path = self.system.save_state(argument or None)
        except OSError as exc:
            raise InputError(f"could not save state: {exc}") from exc
        self.writer(f"State saved to {path}.")
        return None

    def cmd_load(self, argument):
        """Restore the system state from a JSON file."""
        try:
            path = self.system.load_state(argument or None)
        except ValueError as exc:
            raise InputError(str(exc)) from exc
        self.writer(f"State loaded from {path}.")
        return None

    def cmd_quit(self, _argument):
        """Stop the main loop."""
        self.system.stop()
        return False
