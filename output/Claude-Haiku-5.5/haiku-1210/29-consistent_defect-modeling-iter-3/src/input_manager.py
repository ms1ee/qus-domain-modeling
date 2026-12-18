"""Command parsing, input validation and the interactive main loop."""

import logging

from config import SETTINGS
from display import DisplayManager

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Food Delivery Dispatch Simulator. Type 'help' for commands.\n"
    "Each command advances the simulation by one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000)
  status (s)           Funds, riders and their current state
  orders (o)           All orders with timing and assignment
  riders (r)           Status change log of every rider
  map (m)              ASCII map of riders, restaurants and customers
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [path] (v)      Save parameters, riders and orders to JSON
  history              Show command history
  !! / !n              Repeat last command / command number n
  help (h, ?)          Show this help
  quit (q) / exit (x)  Exit the program"""

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Parse and execute user commands.

    Attributes:
        manager (SystemManager): The system being controlled.
        display (DisplayManager): Renderer for output.
        command_history (list[str]): Commands entered so far.
        max_coordinate (int): Largest accepted input coordinate.
    """

    def __init__(self, manager, display=None, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            manager: The ``SystemManager`` to operate on.
            display: Optional ``DisplayManager``; created when omitted.
            input_func: Callable used to read lines (injectable for tests).
            output_func: Callable used to print text.
        """
        self.manager = manager
        self.display = display or DisplayManager()
        self.command_history = []
        self.max_coordinate = SETTINGS["max_input_coord"]
        self._in = input_func
        self._out = output_func
        self._handlers = {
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

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: Sequence of four strings.

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer input or out-of-range value.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= self.max_coordinate:
                raise ValueError(f"coordinate {value} out of range "
                                 f"0-{self.max_coordinate}")
            values.append(value)
        return values

    def advance_time(self, ticks=1):
        """Advance the simulation and report completed deliveries."""
        for _ in range(ticks):
            completed = self.manager.tick()
            for order in completed:
                self._out(f"[t={self.manager.current_time}] Order #{order.id} "
                          f"delivered by rider #{order.rider_id}")

    def process_line(self, line):
        """Execute one command line.

        Args:
            line: Raw user input.

        Returns:
            False if the program should exit, True otherwise.
        """
        raw = line.strip()
        if not raw:
            return True
        if raw == "!!":
            if not self.command_history:
                self._out("No previous command.")
                return True
            raw = self.command_history[-1]
        elif raw.startswith("!") and raw[1:].isdigit():
            index = int(raw[1:])
            if not 1 <= index <= len(self.command_history):
                self._out(f"No command #{index} in history.")
                return True
            raw = self.command_history[index - 1]

        self.command_history.append(raw)
        parts = raw.split()
        name = SHORTCUTS.get(parts[0].lower(), parts[0].lower())
        handler = self._handlers.get(name)
        if handler is None:
            self._out(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
            return True
        result = handler(parts[1:])
        return result is not False

    def run(self):
        """Run the interactive loop; each iteration is one tick."""
        self._out(WELCOME_TEXT)
        while self.manager.is_running:
            try:
                line = self._in("> ")
                proceed = self.process_line(line)
            except (EOFError, KeyboardInterrupt):
                self._out("\nExiting.")
                self.manager.stop()
                break
            except Exception as exc:
                logger.exception("Command failed")
                self._out(f"Internal error: {exc}. System state preserved.")
                proceed = True
            if not proceed:
                self.manager.stop()
                break
            try:
                self.advance_time(1)
            except Exception:
                logger.exception("Tick failed")
                self._out("Internal error during tick; state recovered.")

    def _cmd_start(self, args):
        """Create an order from arguments or interactive prompt."""
        tokens = list(args)
        if not tokens:
            tokens = self._in("Enter restaurant_x restaurant_y customer_x "
                              "customer_y: ").split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self._out(f"Input error: {exc}")
            return None
        result = self.manager.create_order((rx, ry), (cx, cy))
        self._out(self.display.render_order_result(result))
        return None

    def _cmd_status(self, _args):
        """Show the status snapshot."""
        self._out(self.display.render_status(self.manager))

    def _cmd_orders(self, _args):
        """Show all orders."""
        self._out(self.display.render_orders(self.manager))

    def _cmd_riders(self, _args):
        """Show rider status change logs."""
        self._out(self.display.render_rider_log(self.manager))

    def _cmd_map(self, _args):
        """Show the ASCII map with riders and order points."""
        restaurants = []
        customers = []
        for order in self.manager.order_manager.all_orders():
            if order.status != "completed":
                restaurants.append(order.restaurant_pos)
                customers.append(order.customer_pos)
        self._out(self.display.render_map(
            riders=self.manager.riders,
            restaurants=restaurants,
            customers=customers,
        ))

    def _cmd_tick(self, args):
        """Advance the simulation by several ticks at once."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._out("Input error: tick count must be an integer")
                return None
            if not 1 <= count <= 1000:
                self._out("Input error: tick count must be between 1 and 1000")
                return None
        self.advance_time(count - 1)
        return None

    def _cmd_save(self, args):
        """Persist the system state to a JSON file."""
        path = args[0] if args else "save_state.json"
        if self.manager.save_state(path):
            self._out(f"State saved to {path}")
        else:
            self._out(f"Could not save state to {path}")

    def _cmd_history(self, _args):
        """List the command history."""
        if not self.command_history:
            self._out("History is empty.")
            return
        self._out("\n".join(f"{i}: {c}" for i, c in
                            enumerate(self.command_history, start=1)))

    def _cmd_help(self, _args):
        """Show the help text."""
        self._out(HELP_TEXT)

    def _cmd_quit(self, _args):
        """Exit the program."""
        self._out("Goodbye.")
        return False
