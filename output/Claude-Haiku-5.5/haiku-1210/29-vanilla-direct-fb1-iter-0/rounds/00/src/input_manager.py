"""Command-line input handling: parsing, validation and command dispatch."""

import logging

import constants as C
import globalvar

logger = logging.getLogger(__name__)

try:  # enable history/line editing where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None


def validate_coordinate(value, name="coordinate"):
    """Validate one coordinate and return it as an int.

    Args:
        value: int or string to validate.
        name: Label used in error messages.

    Raises:
        ValueError: If the value is not an integer or is outside 0-800.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(value, str):
        try:
            value = int(value.strip())
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{value}'")
    if not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if not C.COORD_MIN <= value <= C.COORD_MAX:
        raise ValueError(
            f"{name} {value} is out of range "
            f"({C.COORD_MIN}-{C.COORD_MAX})")
    return value


def parse_coordinates(tokens):
    """Parse ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Commas and spaces may both separate the values.

    Args:
        tokens: Iterable of strings.

    Returns:
        List of four validated ints.

    Raises:
        ValueError: On wrong count, non-integer or out-of-range values.
    """
    text = " ".join(str(t) for t in tokens).replace(",", " ")
    parts = text.split()
    if len(parts) != 4:
        raise ValueError(
            f"expected 4 integers (restaurant x y, customer x y), "
            f"got {len(parts)}")
    names = ["restaurant x", "restaurant y", "customer x", "customer y"]
    return [validate_coordinate(p, n) for p, n in zip(parts, names)]


class InputManager:
    """Reads commands from the user and runs the simulation loop."""

    SHORTCUTS = {
        "a": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "w": "wait",
        "h": "history",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer coordinates,
                       0-800). Prompts if no coordinates are given.
  status (s)           Show funds, riders and their orders.
  orders (o)           Show all orders with timing and assignment.
  riders (r)           Show every rider status change log.
  map (m)              Show riders, active orders and routes on the map.
  wait [n] (w)         Advance the simulation by n ticks (default 1).
  save [path]          Save state to JSON (default dispatch_state.json).
  load [path]          Load state from JSON.
  history (h)          Show command history.
  !!                   Repeat the last command.
  help (?)             Show this help.
  quit (q) / exit (x)  Leave the program.
Every command is followed by one simulation tick."""

    def __init__(self, system, display, reader=None, writer=None):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to print output (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.reader = reader or input
        self.writer = writer or print
        self.history = []
        self.last_command = None
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "save": self._cmd_save,
            "load": self._cmd_load,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until quit or end of input."""
        self.writer("Food delivery dispatch simulator. Type 'help' for "
                    "commands.")
        while self.system.is_running():
            try:
                line = self.reader("> ")
            except (EOFError, KeyboardInterrupt):
                self.writer("")
                break
            self.execute(line)
            if not self.system.is_running():
                break
            self.system.tick()

    def read_coordinates(self):
        """Prompt for the four coordinates.

        Returns:
            List of four ints, or None if the user cancelled with an empty
            line.
        """
        labels = ["restaurant x", "restaurant y",
                  "customer x", "customer y"]
        values = []
        for label in labels:
            while True:
                raw = self.reader(f"Enter {label} (0-800, empty to cancel): ")
                raw = raw.strip()
                if raw == "":
                    return None
                try:
                    values.append(validate_coordinate(raw, label))
                    break
                except ValueError as exc:
                    self.writer(f"Error: {exc}. Please try again.")
        return values

    # ------------------------------------------------------------------
    # Command execution
    # ------------------------------------------------------------------
    def execute(self, line):
        """Parse and run one command line, handling all errors.

        Args:
            line: Raw input text.
        """
        text = (line or "").strip()
        if not text:
            return
        if text == "!!":
            if self.last_command is None:
                self.writer("No previous command.")
                return
            text = self.last_command
        self.history.append(text)
        self.last_command = text

        parts = text.split()
        name = parts[0].lower()
        args = parts[1:]
        name = self.SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self.writer(f"Unknown command '{name}'. Type 'help' for a list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self.writer(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - recover and keep running
            logger.exception("Command '%s' failed", name)
            self.writer("Unexpected error; the system state was preserved.")

    def _cmd_start(self, args):
        """Create an order and report the assignment."""
        if args:
            coords = parse_coordinates(args)
        else:
            self.writer("Enter restaurant and customer coordinates (0-800).")
            coords = self.read_coordinates()
            if coords is None:
                self.writer("Order cancelled.")
                return
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        result = self.system.submit_order(res_pos, cus_pos)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        self.writer(f"Order #{order.id} created.")
        self.writer(f"Restaurant grid point: {order.res_pos}   "
                    f"Customer grid point: {order.cus_pos}")
        if new_rider is not None:
            self.writer(f"New rider added: yes (rider #{new_rider.rider_id}, "
                        f"cost {C.RECRUIT_COST}, funds {self.system.funds})")
        else:
            self.writer("New rider added: no")
        if rider is None:
            self.writer("No rider available; the order remains pending.")
            return
        self.writer(f"Assigned to rider #{rider.rider_id} at "
                    f"({rider.x}, {rider.y}), speed {rider.speed} "
                    f"units/tick, status {rider.state_name}, "
                    f"queued orders {len(rider.orders)}")
        self.writer(self.display.route_view(rider, order))

    def _cmd_status(self, args):
        """Show the system status snapshot."""
        self.writer(self.display.status_text(self.system))

    def _cmd_orders(self, args):
        """Show every order."""
        self.writer(self.display.orders_text(self.system.orders.all_orders()))

    def _cmd_riders(self, args):
        """Show the rider status change log."""
        self.writer(self.display.riders_text(self.system.riders))

    def _cmd_map(self, args):
        """Show the map with riders, active orders and routes."""
        self.writer(self.display.map_view(self.system.riders,
                                          self.system.orders.active_orders()))

    def _cmd_wait(self, args):
        """Advance the simulation by ``n`` ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"wait count must be an integer, "
                                 f"got '{args[0]}'")
        if not 1 <= count <= 100000:
            raise ValueError("wait count must be between 1 and 100000")
        self.system.run_ticks(count)
        self.writer(f"Advanced {count} tick(s); current tick {self.system.time}.")

    def _cmd_save(self, args):
        """Save the state to a JSON file."""
        path = args[0] if args else C.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"cannot write '{path}': {exc}")
        self.writer(f"State saved to {path}.")

    def _cmd_load(self, args):
        """Load the state from a JSON file."""
        path = args[0] if args else C.DEFAULT_STATE_FILE
        try:
            self.system.load_state(path)
        except OSError as exc:
            raise ValueError(f"cannot read '{path}': {exc}")
        except (KeyError, TypeError) as exc:
            raise ValueError(f"malformed state file '{path}': {exc}")
        self.writer(f"State loaded from {path}.")

    def _cmd_history(self, args):
        """Show the command history."""
        if not self.history:
            self.writer("No commands in history.")
            return
        for index, entry in enumerate(self.history, start=1):
            self.writer(f"{index:>4}  {entry}")

    def _cmd_help(self, args):
        """Show the help text."""
        self.writer(self.HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the simulation loop."""
        globalvar.set_value("running", False)
        self.writer("Exiting simulator.")
