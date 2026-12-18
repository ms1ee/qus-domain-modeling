"""Command parsing, input validation and the interactive command loop."""

import logging

from grid_map import INPUT_MAX, INPUT_MIN
from rider import STATE_NAMES

logger = logging.getLogger(__name__)

DEFAULT_STATE_FILE = "dispatch_state.json"

ALIASES = {
    "s": "start",
    "st": "status",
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

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-1000)
  status (st)          Show funds, riders and their orders
  orders (o)           Show every order
  riders (r)           Show the status change log of all riders
  map (m)              Show the street map with riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [file]          Save state to a JSON file
  load [file]          Load state from a JSON file
  history              Show command history
  !!                   Repeat the previous command
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program"""


class InputManager:
    """Parses user commands, validates arguments and dispatches handlers.

    Attributes:
        system (SystemManager): The simulation being controlled.
        display (DisplayManager): Renderer for output text.
        command_history (list[str]): Raw commands entered this session.
    """

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print text.
        """
        self.system = system
        self.display = display
        self._input = input_func
        self._output = output_func
        self.command_history = []
        self._handlers = {
            "start": self.handle_start,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "tick": self.handle_tick,
            "save": self.handle_save,
            "load": self.handle_load,
            "history": self.handle_history,
            "help": self.handle_help,
            "quit": self.handle_quit,
            "exit": self.handle_quit,
        }

    def out(self, text=""):
        """Write a line of text to the output."""
        self._output(text)

    @staticmethod
    def parse_command(line):
        """Split a raw line into a lower-case command and its arguments.

        Args:
            line: Raw input line.

        Returns:
            tuple[str, list[str]]: Canonical command name and argument tokens.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        cmd = parts[0].lower()
        return ALIASES.get(cmd, cmd), parts[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-1000.

        Args:
            tokens: Four string tokens.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            ValueError: On wrong count, non-integer values or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("Expected exactly 4 integers: "
                             "restaurant_x restaurant_y customer_x customer_y.")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not INPUT_MIN <= value <= INPUT_MAX:
                raise ValueError(f"Coordinate {value} is outside the range "
                                 f"{INPUT_MIN}-{INPUT_MAX}.")
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive command loop until the system stops."""
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out()
                self.system.stop()
                break
            line = line.strip()
            if line == "!!":
                if not self.command_history:
                    self.out("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self.out(f"Repeating: {line}")
            if not line:
                continue
            self.command_history.append(line)
            cmd, args = self.parse_command(line)
            handler = self._handlers.get(cmd)
            if handler is None:
                self.out(f"Unknown command '{cmd}'. Type 'help' for commands.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                self.out(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Command '%s' failed", cmd)
                self.out(f"Error: {exc}")

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def handle_start(self, args):
        """Place a new order and show the assignment and route map."""
        if not args:
            args = self._input("Enter restaurant_x restaurant_y "
                               "customer_x customer_y: ").split()
        coords = self.parse_coordinates(args)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        self.out(f"Order #{order.id} accepted.")
        self.out(f"Restaurant (grid): {order.restaurant}")
        self.out(f"Customer (grid): {order.customer}")
        if result["new_rider"]:
            self.out(f"New rider added: yes (Rider #{rider.rider_id})")
        else:
            self.out("New rider added: no")
        self.out(f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
                 f"speed {rider.speed} units/tick, "
                 f"state {STATE_NAMES[rider.state]}")
        self.out(f"Route: {result['distance']} units, about {result['eta']} "
                 f"ticks at speed {rider.speed} (queued orders not included)")
        self.out(self.display.render_map(routes=[result["route"]]))

    def handle_status(self, args):
        """Show the system status snapshot."""
        self.out(self.display.format_status())

    def handle_orders(self, args):
        """Show the order table."""
        self.out(self.display.format_orders())

    def handle_riders(self, args):
        """Show the rider status change log."""
        self.out(self.display.format_rider_log())

    def handle_map(self, args):
        """Show the ASCII street map."""
        self.out(self.display.render_map())

    def handle_tick(self, args):
        """Advance the simulation clock."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.") from None
        limit = self.system.config["max_ticks_per_command"]
        if not 1 <= steps <= limit:
            raise ValueError(f"Tick count must be between 1 and {limit}.")
        deliveries = self.system.tick(steps)
        self.out(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}. "
                 f"Deliveries completed: {deliveries}.")

    def handle_save(self, args):
        """Save the simulation state to a file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.save_state(path)
        self.out(f"State saved to {path}.")

    def handle_load(self, args):
        """Load the simulation state from a file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.load_state(path)
        self.out(f"State loaded from {path}.")

    def handle_history(self, args):
        """Show the command history."""
        if not self.command_history:
            self.out("No commands entered yet.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self.out(f"{index:>4}  {line}")

    def handle_help(self, args):
        """Show the command reference."""
        self.out(HELP_TEXT)

    def handle_quit(self, args):
        """Exit the program."""
        self.system.stop()
        self.out("Goodbye.")
