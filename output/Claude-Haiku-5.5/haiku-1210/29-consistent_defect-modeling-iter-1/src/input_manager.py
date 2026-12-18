"""Command parsing, input validation and command dispatch."""

import logging
import re

try:
    import readline  # noqa: F401  (line editing and history when available)
except ImportError:  # pragma: no cover - readline is missing on some platforms
    pass

from order_model import STATUS_PENDING

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
MAX_TICKS_PER_COMMAND = 1000
HISTORY_DISPLAY = 20

COMMAND_ALIASES = {
    "start": "start", "s": "start", "order": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick", "wait": "tick",
    "history": "history", "hist": "history",
    "help": "help", "?": "help", "h": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-1000 each)
  status (st)          Funds, riders and their current orders
  orders (o)           Details of all orders
  riders (r)           Event log of every rider
  map (m)              ASCII map with riders, restaurants and customers
  tick (t) [n]         Advance simulated time by n ticks (default 1)
  history (hist)       Show recent commands
  !!                   Repeat the previous command
  help (h, ?)          Show this help
  quit (q, exit)       Save state and exit"""


def parse_coordinates(text):
    """Parse four integer coordinates separated by spaces or commas.

    Args:
        text: Raw user text, e.g. ``"100 200 500 600"``.

    Returns:
        List of four integers ``[rx, ry, cx, cy]``.

    Raises:
        ValueError: If the count, type or range of the values is invalid.
    """
    tokens = [token for token in re.split(r"[\s,]+", text.strip()) if token]
    if len(tokens) != 4:
        raise ValueError("expected exactly 4 integers: "
                         "restaurant_x restaurant_y customer_x customer_y")
    values = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(f"coordinate {value} is outside the range "
                             f"{COORD_MIN}-{COORD_MAX}")
        values.append(value)
    return values


class InputManager:
    """Reads user commands, validates them and dispatches to handlers."""

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: The :class:`SystemManager` to operate on.
            display: The :class:`DisplayManager` used for output.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print output.
        """
        self.system = system
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.command_history = []
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def _out(self, text=""):
        """Print a line through the configured output function."""
        self.output_func(text)

    def run(self):
        """Run the interactive loop until the system stops.

        Each loop iteration corresponds to a user command; simulated time
        advances through ``start`` and ``tick``.
        """
        self._out("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units). "
                  "Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._out("")
                self._out("Exiting.")
                self.system.is_running = False
                break
            line = (raw or "").strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._out("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self._out(f"Repeating: {line}")
            self.command_history.append(line)
            self.execute(line)

    def execute(self, line):
        """Parse and run a single command line.

        Args:
            line: Raw command text.
        """
        parts = line.split()
        name = parts[0].lower()
        args = parts[1:]
        command = COMMAND_ALIASES.get(name)
        if command is None:
            self._out(f"Unknown command '{name}'. Type 'help' for the list.")
            return
        try:
            self._handlers[command](args)
        except ValueError as exc:
            self._out(f"Input error: {exc}")
        except Exception:
            logger.exception("Command '%s' failed", line)
            self._out("Unexpected error while running the command; "
                      "system state has been preserved.")

    def _prompt_coordinates(self):
        """Prompt until valid coordinates are entered or the user cancels.

        Returns:
            List of four integers, or ``None`` if cancelled.
        """
        prompt = ("Enter restaurant x y and customer x y "
                  "(0-1000, e.g. 100 200 500 600; 'cancel' to abort): ")
        while True:
            text = self.input_func(prompt)
            if text.strip().lower() in ("cancel", "c", "q"):
                self._out("Order cancelled.")
                return None
            try:
                return parse_coordinates(text)
            except ValueError as exc:
                self._out(f"Input error: {exc}")

    def _cmd_start(self, args):
        """Handle ``start``: create an order, simulate delivery, show the route."""
        if len(args) == 4:
            values = parse_coordinates(" ".join(args))
        elif args:
            raise ValueError("start expects exactly 4 coordinates")
        else:
            values = self._prompt_coordinates()
            if values is None:
                return
        restaurant, customer = values[0:2], values[2:4]
        order, new_rider = self.system.submit_order(restaurant, customer)
        self._out(f"Order #{order.id} created at t={order.start_time}")
        self._out(f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})  "
                  f"Customer grid point: ({order.customer_x}, {order.customer_y})")
        if new_rider is not None:
            self._out(f"New rider recruited: #{new_rider.rider_id} "
                      f"(cost {self.system.config['recruit_cost']}, "
                      f"funds now {self.system.funds})")
        else:
            self._out("New rider recruited: no")
        if order.status == STATUS_PENDING:
            self._out("No rider could be assigned (insufficient funds). "
                      "The order remains pending.")
            return
        result = self.system.simulate_until_delivered(order)
        rider = self.system.find_rider(order.rider_id)
        if rider is not None:
            self._out(f"Assigned rider: #{rider.rider_id}  speed: {rider.speed} units/tick")
        if result["delivered"]:
            self._out(f"Delivered in {order.time_taken} ticks "
                      f"(distance {order.distance:.0f} units)")
        else:
            self._out(f"Not delivered within {self.system.config['max_route_ticks']} "
                      f"ticks; use 'tick' to continue.")
        self._out("Route map (* = route, S = restaurant, C = customer, R = rider):")
        self._out(self.display.render_map(route=result["route"]))

    def _cmd_status(self, args):
        """Handle ``status``."""
        self._out(self.display.status_report())

    def _cmd_orders(self, args):
        """Handle ``orders``."""
        self._out(self.display.orders_report())

    def _cmd_riders(self, args):
        """Handle ``riders``."""
        self._out(self.display.rider_log_report())

    def _cmd_map(self, args):
        """Handle ``map``."""
        self._out(self.display.render_map())

    def _cmd_tick(self, args):
        """Handle ``tick [n]``: advance simulated time."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        self._out(f"Advanced {count} tick(s); current time t={self.system.current_time}")

    def _cmd_history(self, args):
        """Handle ``history``."""
        if not self.command_history:
            self._out("No commands yet.")
            return
        start = max(0, len(self.command_history) - HISTORY_DISPLAY)
        for index in range(start, len(self.command_history)):
            self._out(f"{index + 1:>4}  {self.command_history[index]}")

    def _cmd_help(self, args):
        """Handle ``help``."""
        self._out(HELP_TEXT)

    def _cmd_quit(self, args):
        """Handle ``quit``/``exit``."""
        self.system.is_running = False
        self._out("Goodbye.")
