"""Command parsing, input validation and the interactive command loop."""

import logging

try:  # Enables line editing and history on platforms that support readline.
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    readline = None

import globalvar
from display import DisplayManager
from grid_map import MAP_SIZE
from order import DispatchError, OrderManager

logger = logging.getLogger(__name__)

QUIT = "quit"
TICK = "tick"
NOOP = "noop"

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

BANNER = (
    "Food Delivery Order Dispatch Simulator (8x8 grid, 800x800 units)\n"
    "Type 'help' for commands. Every command advances the simulation by one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant, customer). Shows route map.
  status  (s)          Funds, tick and every rider's position/status/orders.
  orders  (o)          All orders with timing, distance and rider.
  riders  (r)          Full status-change log of every rider.
  map     (m)          Show the ASCII map.
  tick [n]  (t)        Advance the simulation by n ticks (default 1).
  history  (hist)      Show command history.
  !!                   Repeat the previous command.
  help  (h, ?)         Show this help.
  quit  (q) / exit (x) Exit the program.
"""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers."""

    def __init__(self, system, display=None, order_manager=None,
                 input_func=None, output_func=None, snapshot_path=None):
        """Create the input manager.

        Args:
            system: The ``SystemManager`` controlling the simulation.
            display: Optional ``DisplayManager``.
            order_manager: Optional ``OrderManager``.
            input_func: Callable used to read lines (defaults to ``input``).
            output_func: Callable used to print lines (defaults to ``print``).
            snapshot_path: Optional JSON path written on exit.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.order_manager = order_manager or OrderManager()
        self.command_history = []
        self.snapshot_path = snapshot_path
        self._input = input_func or input
        self._output = output_func or print
        self._commands = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def _print(self, text):
        self._output(text)

    @staticmethod
    def parse_command(line):
        """Split a line into a canonical command name and its arguments."""
        tokens = line.strip().split()
        if not tokens:
            return None, []
        name = tokens[0].lower()
        return ALIASES.get(name, name), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Raises:
            ValueError: If the count, type or range of any value is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is outside 0-{MAP_SIZE}")
            values.append(value)
        return values

    @staticmethod
    def _parse_positive_int(text, name, maximum):
        try:
            value = int(text)
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{text}'") from None
        if not 1 <= value <= maximum:
            raise ValueError(f"{name} must be between 1 and {maximum}")
        return value

    def process(self, line):
        """Execute one command line.

        Returns:
            ``QUIT`` to end the session, ``TICK`` if the command should be
            followed by one simulation tick, or ``NOOP`` otherwise. Errors are
            reported to the user and never propagate.
        """
        stripped = line.strip()
        if not stripped:
            return NOOP
        if stripped == "!!":
            if not self.command_history:
                self._print("No previous command to repeat.")
                return NOOP
            stripped = self.command_history[-1]
            self._print(f"Repeating: {stripped}")
        self.command_history.append(stripped)

        name, args = self.parse_command(stripped)
        handler = self._commands.get(name)
        if handler is None:
            self._print(f"Unknown command '{name}'. Type 'help' for the list.")
            return NOOP
        try:
            return handler(args)
        except (ValueError, DispatchError) as exc:
            self._print(f"Error: {exc}")
            logger.warning("rejected command %r: %s", stripped, exc)
        except Exception:  # pylint: disable=broad-except
            logger.exception("unexpected failure running %r", stripped)
            self._print("Internal error; system state has been preserved.")
        return NOOP

    def run(self):
        """Run the interactive loop until quit, EOF or interruption."""
        self._print(BANNER)
        try:
            while self.system.is_running:
                try:
                    line = self._input("dispatch> ")
                except (EOFError, KeyboardInterrupt):
                    self._print("")
                    break
                outcome = self.process(line)
                if outcome == QUIT:
                    break
                if outcome == TICK:
                    self.system.tick()
        finally:
            self.system.stop()
            self._save_snapshot()
            self._print("Goodbye.")

    def _save_snapshot(self):
        if not self.snapshot_path:
            return
        try:
            self.system.save_snapshot(self.snapshot_path)
        except OSError as exc:
            logger.error("could not save snapshot: %s", exc)

    def _cmd_start(self, args):
        if args:
            tokens = args
        else:
            tokens = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        rx, ry, cx, cy = self.parse_coordinates(tokens)

        riders_before = len(globalvar.get_value("riders", []))
        order = self.order_manager.create_order([rx, ry], [cx, cy])
        rider = self.order_manager.dispatch(order)
        new_rider = len(globalvar.get_value("riders", [])) > riders_before
        estimate = rider.estimate_ticks()

        self._print(f"Order #{order.id} accepted at tick {self.system.current_tick}.")
        self._print(f"Restaurant grid point: {order.res_pos} (input {rx}, {ry})")
        self._print(f"Customer grid point: {order.cus_pos} (input {cx}, {cy})")
        self._print(f"New rider added: {'yes' if new_rider else 'no'}")
        self._print(f"Assigned rider: {rider.rider_id} | speed {rider.speed} units/tick "
                    f"| estimated time {estimate} ticks")
        self._print(self.display.render_map(route_rider=rider))
        return TICK

    def _cmd_status(self, _args):
        self._print(self.display.render_status())
        issues = self.system.check_consistency()
        if issues:
            self._print("Consistency issues detected: " + "; ".join(issues))
        return NOOP

    def _cmd_orders(self, _args):
        self._print(self.display.render_orders())
        return NOOP

    def _cmd_riders(self, _args):
        self._print(self.display.render_rider_log())
        return NOOP

    def _cmd_map(self, _args):
        self._print(self.display.render_map())
        return NOOP

    def _cmd_tick(self, args):
        steps = 1
        if args:
            steps = self._parse_positive_int(args[0], "tick count", 1000)
        self.system.tick(steps)
        self._print(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}.")
        return NOOP

    def _cmd_history(self, _args):
        if not self.command_history:
            self._print("No commands yet.")
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"{index:>3}  {command}")
        return NOOP

    def _cmd_help(self, _args):
        self._print(HELP_TEXT)
        return NOOP

    def _cmd_quit(self, _args):
        return QUIT
