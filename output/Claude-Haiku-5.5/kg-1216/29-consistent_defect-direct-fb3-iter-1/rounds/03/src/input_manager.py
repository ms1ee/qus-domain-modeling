"""Command-line interaction: parsing, validation, dispatch and history."""

import logging
import re

from display import DisplayManager  # noqa: F401  (documented collaborator)
from globalvar import get_value, set_value
from path_planner import INPUT_MAX, INPUT_MIN, PathPlanner
from rider import RIDER_SPEED
from system import DEFAULT_STATE_PATH

try:  # enables arrow-key editing and history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

_INT_PATTERN = re.compile(r"^[+-]?\d+$")
_HISTORY_PATTERN = re.compile(r"^!(\d+)$")
MAX_TICKS_PER_COMMAND = 10000

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
}

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for the command list. Shortcuts: s, st, o, r, m, t, w, h, q."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Place an order (restaurant then customer, 0-1000)
  status                Show funds, riders and their orders
  orders                Show all order details
  riders                Show every rider's status-change history
  map                   Show the ASCII map with riders and active orders
  tick [n]              Advance the simulation by n ticks (default 1)
  save [path]           Save state as JSON (default dispatch_state.json)
  history               Show command history (use !n or !! to re-run)
  help                  Show this help
  quit | exit           Leave the program"""


def parse_coordinates(tokens):
    """Validate and convert four command tokens into integer coordinates.

    Args:
        tokens: Sequence of strings expected to hold four integers.

    Returns:
        List of four integers ``[rx, ry, cx, cy]``.

    Raises:
        ValueError: On wrong count, non-integer content or out-of-range values.
    """
    if len(tokens) != 4:
        raise ValueError(f"expected 4 integer coordinates, got {len(tokens)}")
    values = []
    for token in tokens:
        if not _INT_PATTERN.match(token):
            raise ValueError(f"'{token}' is not an integer")
        value = int(token)
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(
                f"coordinate {value} is out of range {INPUT_MIN}-{INPUT_MAX}"
            )
        values.append(value)
    return values


class InputManager:
    """Reads commands from the user and executes them against the system."""

    def __init__(self, system, order_manager, display, input_func=input, output_func=print):
        """Create the command interface.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_func: Callable used to read lines (injectable for testing).
            output_func: Callable used to print lines.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.planner = PathPlanner()
        self.history = []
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

    def _print(self, text=""):
        """Print text through the configured output function."""
        self.output_func(text)

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        self._print(WELCOME)
        while self.system.is_running():
            try:
                raw = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self.system.stop()
                break
            line = self._resolve_history(raw.strip())
            if not line:
                continue
            self.history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Command '%s' failed", line)
                self._print(f"Unexpected error: {exc}. The system state is preserved.")
        self._print("Goodbye.")

    def _resolve_history(self, line):
        """Expand ``!!`` and ``!n`` references; return None on invalid reference."""
        if line == "!!":
            if not self.history:
                self._print("No command history yet.")
                return None
            return self.history[-1]
        match = _HISTORY_PATTERN.match(line)
        if match:
            index = int(match.group(1))
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            self._print(f"No history entry #{index}.")
            return None
        return line

    def execute(self, line):
        """Parse one command line and run the matching handler.

        Args:
            line: Raw command text.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return
        command = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        handler = self._handlers.get(command)
        if handler is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return
        handler(tokens[1:])

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args):
        """Create an order and show the assignment result and route map."""
        if args:
            tokens = args
        else:
            self._print("Enter: restaurant_x restaurant_y customer_x customer_y (0-1000)")
            tokens = self.input_func("coords> ").replace(",", " ").split()
        try:
            rx, ry, cx, cy = parse_coordinates(tokens)
        except ValueError as exc:
            self._print(f"Input error: {exc}")
            return

        result = self.order_manager.submit((rx, ry), (cx, cy))
        order = result["order"]
        self._print(f"Order #{order.id} created.")
        self._print(f"Restaurant grid point: {order.restaurant}")
        self._print(f"Customer grid point  : {order.customer}")
        self._print(f"New rider added      : {'Yes' if result['recruited'] else 'No'}")

        rider = result["rider"]
        if rider is None:
            self._print(
                "No rider available and funds are insufficient to recruit. "
                "The order is queued."
            )
            return

        to_restaurant = self.planner.route_points(rider.position, order.restaurant)
        to_customer = self.planner.route_points(order.restaurant, order.customer)
        route = to_restaurant + to_customer
        eta = self.planner.eta_ticks(rider.position, order.restaurant, rider.speed)
        eta += self.planner.eta_ticks(order.restaurant, order.customer, rider.speed)
        self._print(self.display.format_route(rider, route, rider.speed, eta))
        self._print(self.display.render_map(route=route))

    def _cmd_status(self, args):
        """Print funds, rider count, and each rider's state and orders."""
        pending = self.order_manager.pending_count()
        self._print(
            self.display.format_status(self.system.funds, self.system.riders, pending)
        )

    def _cmd_orders(self, args):
        """Print the details of every order created in this session."""
        self._print(self.display.format_orders(get_value("orders", []) or []))

    def _cmd_riders(self, args):
        """Print the status-change history of every rider."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        self._print(self.display.render_map())

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks and show events."""
        count = 1
        if args:
            if not _INT_PATTERN.match(args[0]) or int(args[0]) < 1:
                self._print("Input error: tick count must be a positive integer")
                return
            count = min(int(args[0]), MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            assignments = self.order_manager.dispatch()
            for item in assignments:
                self._print(
                    f"  dispatched order #{item['order'].id} to rider {item['rider'].rider_id}"
                )
            events = self.system.advance()
            if events:
                self._print(self.display.format_events(events))
        self._print(
            f"Tick {self.system.tick_count}: funds={self.system.funds}, "
            f"riders={len(self.system.riders)}, "
            f"pending={self.order_manager.pending_count()}"
        )

    def _cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            written = self.system.save_state(path)
            self._print(f"State saved to {written}")
        except OSError as exc:
            self._print(f"Save failed: {exc}")

    def _cmd_history(self, args):
        """List previously entered commands."""
        if not self.history:
            self._print("No command history yet.")
            return
        for index, entry in enumerate(self.history, start=1):
            self._print(f"  {index:>3}  {entry}")

    def _cmd_help(self, args):
        """Print the command reference."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        set_value("running", False)
