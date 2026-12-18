"""Command parsing, input validation, and the interactive command loop."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from display import DisplayManager
from globalvar import get_config
from order_model import Order
from system import SystemManager

logger = logging.getLogger("dispatch.input")

MIN_COORD = 0
MAX_COORD = 800
MAX_TICKS_PER_COMMAND = 10000

ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "n": "start",
    "c": "check",
    "w": "save",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-800)
  status  (s)          Funds, riders, and their current state
  orders  (o)          Details of all orders
  riders  (r)          Event log of every rider status change
  map     (m)          ASCII map with riders and open orders
  tick [n]  (t)        Advance the simulation by n ticks (default 1)
  check   (c)          Run system consistency checks and repair
  save [path]  (w)     Save a JSON snapshot of the simulation
  history  (y)         Show previously entered commands
  help    (h, ?)       Show this help
  quit    (q), exit (x) Leave the program"""


class InputManager:
    """Parses user commands, validates input, and dispatches handlers.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for all text output.
        command_history: Commands entered during this session.
    """

    def __init__(
        self,
        system: SystemManager,
        display: Optional[DisplayManager] = None,
        reader: Optional[Callable[[str], str]] = None,
        writer: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: Initialised SystemManager.
            display: Optional DisplayManager; a default one is created if None.
            reader: Function used to read a line of input (default ``input``).
            writer: Function used for output (default ``print``).
        """
        self.system = system
        self.display = display or DisplayManager(
            int(get_config("grid_size", 8)), int(get_config("cell_size", 100))
        )
        self.command_history: List[str] = []
        self._read = reader or input
        self._write = writer or print
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Parsing and validation
    # ------------------------------------------------------------------
    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments."""
        tokens = line.strip().split()
        if not tokens:
            return "", []
        word = tokens[0].lower()
        return ALIASES.get(word, word), tokens[1:]

    @staticmethod
    def parse_int(token: str, label: str) -> int:
        """Convert a token to an integer with a descriptive error.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"{label} must be an integer, got '{token}'"
            ) from exc

    @classmethod
    def validate_coordinates(cls, values: Sequence[str]) -> List[int]:
        """Validate the four coordinate tokens of an order.

        Args:
            values: Tokens ``[restaurant_x, restaurant_y, customer_x,
                customer_y]``.

        Returns:
            The four values as integers.

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        labels = ("restaurant x", "restaurant y", "customer x", "customer y")
        if len(values) != 4:
            raise ValueError(
                "expected 4 integers: restaurant x y, customer x y "
                f"(got {len(values)})"
            )
        result = []
        for label, token in zip(labels, values):
            value = cls.parse_int(token, label)
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"{label} {value} is out of range {MIN_COORD}-{MAX_COORD}"
                )
            result.append(value)
        return result

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def dispatch(self, line: str) -> bool:
        """Execute one command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            True if the program should keep running.
        """
        command, args = self.parse_command(line)
        if not command:
            return self.system.is_running
        self.command_history.append(line.strip())
        handler = self._handlers.get(command)
        if handler is None:
            self._write(f"Unknown command '{command}'. "
                        "Type 'help' for the command list.")
            return self.system.is_running
        try:
            handler(args)
        except ValueError as exc:
            self._write(f"Input error: {exc}")
        except Exception as exc:  # Error recovery keeps the session alive.
            logger.exception("Command '%s' failed", command)
            self._write(f"Unexpected error: {exc}. Running repair...")
            for issue in self.system.check_consistency(repair=True):
                self._write(f"  repaired: {issue}")
        return self.system.is_running

    def run(self) -> None:
        """Run the interactive loop until the user quits or input ends.

        Simulated time advances only through the ``tick`` command, where each
        iteration of the tick loop is one unit of simulated time.
        """
        self._write("Food delivery dispatch simulator. "
                    "Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._read("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._write("")
                self.system.shutdown()
                break
            if not self.dispatch(line):
                break
        self._write("Goodbye.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Place an order and show the assignment and route."""
        values = list(args)
        if len(values) < 4:
            prompt = ("Enter restaurant x y and customer x y "
                      "(4 integers, 0-800): ")
            values += self._read(prompt).split()
        rx, ry, cx, cy = self.validate_coordinates(values)

        result = self.system.submit_order((rx, ry), (cx, cy))
        order: Order = result["order"]
        rider = result["rider"]
        tick = self.system.current_tick

        self._write(f"Order #{order.id} created at tick {tick}.")
        self._write(f"  Restaurant: input ({rx},{ry}) -> grid center "
                    f"{order.restaurant_pos}")
        self._write(f"  Customer:   input ({cx},{cy}) -> grid center "
                    f"{order.customer_pos}")
        if result["new_rider"]:
            ids = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            self._write(f"  New rider added: {ids}")
        else:
            self._write("  New rider added: no")

        if rider is None:
            self._write("  No rider available; the order is pending.")
            return

        self._write(f"  Assigned to rider #{rider.rider_id} at "
                    f"({rider.x},{rider.y}), speed {rider.speed} units/tick")
        points, total = self._route_for(rider, order)
        eta = math.ceil(total / rider.speed) if rider.speed > 0 else 0
        self._write(f"  Route: {total} units, estimated {eta} tick(s) "
                    "(pickup + delivery)")
        labels = {
            self._cell(rider.x, rider.y): "R",
            self._cell(*order.customer_pos): "C",
            self._cell(*order.restaurant_pos): "S",
        }
        self._write(self.display.render_route(points, labels))

    def _cell(self, x: int, y: int) -> Tuple[int, int]:
        """Return the grid cell indices for a map coordinate."""
        cell = self.system.grid.cell_at(x, y)
        return cell.grid_x, cell.grid_y

    def _route_for(self, rider, order: Order):
        """Build the full pickup-then-delivery point list and its length."""
        planner = self.system.path_planner
        pickup = planner.route_points((rider.x, rider.y), order.restaurant_pos)
        deliver = planner.route_points(order.restaurant_pos,
                                       order.customer_pos)
        points = [(rider.x, rider.y)] + pickup + deliver
        total = sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                    for a, b in zip(points, points[1:]))
        return points, total

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, rider count and each rider's state and orders."""
        self._write(self.display.render_status(
            self.system.funds,
            self.system.current_tick,
            self.system.riders,
            self.system.order_manager.open_orders(),
        ))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for every order."""
        self._write(self.display.render_orders(
            self.system.order_manager.order_history))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of all riders."""
        self._write(self.display.render_riders(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and open orders."""
        self._write(self.display.render_map(
            self.system.riders,
            self.system.order_manager.open_orders(),
        ))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self.parse_int(args[0], "tick count")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        completed: List[Order] = []
        for _ in range(count):
            completed.extend(self.system.tick())
        self._write(
            f"Advanced {count} tick(s). Now at tick "
            f"{self.system.current_tick}, funds {self.system.funds}, "
            f"riders {len(self.system.riders)}."
        )
        for order in completed:
            self._write(f"  Delivered order #{order.id} by rider "
                        f"#{order.rider_id} in {order.time_taken} tick(s).")

    def cmd_check(self, args: List[str]) -> None:
        """Run consistency checks and report repairs."""
        issues = self.system.check_consistency(repair=True)
        if not issues:
            self._write("System state is consistent.")
        else:
            self._write("Repaired inconsistencies:")
            for issue in issues:
                self._write(f"  - {issue}")

    def cmd_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the simulation."""
        path = args[0] if args else None
        try:
            saved = self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save state: {exc}") from exc
        self._write(f"State saved to {saved}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the commands entered in this session."""
        if not self.command_history:
            self._write("No commands entered yet.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self._write(f"  {index:>3}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        self._write(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.system.shutdown()
        self._write("Shutting down...")
