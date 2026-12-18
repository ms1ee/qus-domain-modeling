"""Command-line parsing, input validation and command dispatch."""

import logging
import re

logger = logging.getLogger(__name__)

BANNER = """
==========================================
 Food Delivery Order Dispatch Simulator
==========================================
Type 'help' for the list of commands.
"""

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Create an order (restaurant then customer, 0-1000)
  status (s)            Show funds, riders and their orders
  orders (o)            Show all order details
  riders (r)            Show every rider status change log
  tick [n] (t)          Advance simulation by n ticks (default 1)
  save [path]           Save state to a JSON file (default dispatch_state.json)
  history               Show command history
  !!                    Repeat the previous command
  help (h, ?)           Show this help
  quit (q) / exit (x)   Leave the program"""

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "hist": "history",
}

MAX_COORD = 1000
MAX_TICKS = 10000


class InputManager:
    """Parses user commands and drives the system.

    Attributes:
        system: SystemManager instance.
        display: DisplayManager instance.
        command_history: Executed command lines, oldest first.
    """

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print output (injectable).
        """
        self.system = system
        self.display = display
        self.command_history = []
        self._input = input_func
        self._print = output_func
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the interactive main loop until the system stops.

        Each command is read, validated and executed. Unexpected errors are
        logged and the system state is repaired so the loop can continue.
        """
        self._print(BANNER)
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except EOFError:
                self._print("\nInput closed. Exiting.")
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self._print("Repeating: %s" % line)
            self.command_history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # keep the loop alive on any failure
                logger.exception("Command failed: %s", line)
                self._print("Error while running command: %s" % exc)
                fixed = self.system.recover()
                if fixed:
                    self._print("State recovered (%d rider(s) corrected)." % fixed)

    def execute(self, line):
        """Parse and execute a single command line.

        Args:
            line: Raw command text.
        """
        parts = line.split()
        if not parts:
            return
        name = ALIASES.get(parts[0].lower(), parts[0].lower())
        args = parts[1:]
        handler = self._handlers.get(name)
        if handler is None:
            self._print("Unknown command '%s'. Type 'help' for options." % parts[0])
            return
        handler(args)

    # ----- validation helpers -----------------------------------------
    def _read_coordinates(self, args):
        """Read four integer coordinates from args or from a prompt.

        Args:
            args: Tokens following the 'start' command.

        Returns:
            List of four ints [restaurant_x, restaurant_y, customer_x, customer_y].

        Raises:
            ValueError: If the input has the wrong count, a non-integer value,
                or a coordinate outside 0-1000.
        """
        if args:
            text = " ".join(args)
        else:
            text = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
        tokens = [token for token in re.split(r"[\s,]+", text.strip()) if token]
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers (restaurant_x restaurant_y customer_x customer_y), got %d"
                % len(tokens)
            )
        values = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError("'%s' is not an integer" % token)
        for value in values:
            if not 0 <= value <= MAX_COORD:
                raise ValueError("coordinate %d is outside the range 0-%d" % (value, MAX_COORD))
        return values

    # ----- command handlers -------------------------------------------
    def _cmd_start(self, args):
        """Create and dispatch an order."""
        try:
            rx, ry, cx, cy = self._read_coordinates(args)
        except ValueError as exc:
            self._print("Invalid input: %s" % exc)
            return
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        self._print("Order #%d created at tick %d." % (order.id, order.start_time))
        self._print(
            "Restaurant grid point: (%d, %d)" % result["restaurant"]
        )
        self._print("Customer grid point: (%d, %d)" % result["customer"])
        if result["new_rider_added"]:
            self._print(
                "New rider added: yes (rider #%d)" % result["new_rider_id"]
            )
        else:
            self._print("New rider added: no")
        if result["rider_id"] is None:
            self._print("No rider available; order #%d is pending." % order.id)
            return
        self._print(
            "Assigned rider: #%d | distance: %.0f units | speed: %d units/tick | "
            "estimated time: %s ticks"
            % (
                result["rider_id"],
                result["distance"],
                self.system.get_rider(result["rider_id"]).speed,
                result["eta_ticks"],
            )
        )
        self._print("Route map:")
        self._print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.active_orders(),
                route=result["route"],
            )
        )

    def _cmd_status(self, args):
        """Show the system status snapshot."""
        self._print(self.display.render_status(self.system))

    def _cmd_orders(self, args):
        """Show details for all orders."""
        self._print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args):
        """Show the status change log of every rider."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def _cmd_tick(self, args):
        """Advance the simulation by the requested number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print("Invalid input: tick count must be an integer")
                return
            if not 1 <= count <= MAX_TICKS:
                self._print("Invalid input: tick count must be between 1 and %d" % MAX_TICKS)
                return
        self.system.run_ticks(count)
        self._print(
            "Advanced %d tick(s). Current time: %d" % (count, self.system.current_time)
        )

    def _cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print("Could not save state: %s" % exc)
            return
        self._print("State saved to %s" % path)

    def _cmd_history(self, args):
        """Show the command history."""
        if not self.command_history:
            self._print("No commands yet.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self._print("%3d  %s" % (index, line))

    def _cmd_help(self, args):
        """Show the help text."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        self._print("Goodbye.")
