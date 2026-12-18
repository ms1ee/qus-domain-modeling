"""Command parsing, validation and the interactive command loop."""

import logging

try:
    import readline  # Enables arrow-key editing and history where available.
except ImportError:  # pragma: no cover - platform dependent
    readline = None

import globalvar
from config import HISTORY_LIMIT, MAP_SIZE, MAX_TICKS_PER_COMMAND
from display import DisplayManager
from order import DispatchError, OrderManager
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class InputError(ValueError):
    """Raised when user input is malformed or out of range."""


class InputManager:
    """Parses user commands and dispatches them to the simulator components.

    Commands:
        start [rx ry cx cy]  - submit an order (prompts if no arguments).
        status               - funds, riders and active orders.
        orders               - all orders with timing details.
        riders               - status-change history of every rider.
        map                  - current ASCII map.
        tick [n]             - advance the simulated clock by n ticks.
        history              - list the commands entered this session.
        help                 - show this help.
        quit / exit          - leave the program.

    Shortcuts: s, st, o, r, m, t, h, ?, q, e, hist, and !! to repeat.
    """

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
        "e": "exit",
        "hist": "history",
    }

    HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant then customer, 0-800)
  status               Show system funds, riders and active orders
  orders               Show all orders with timing and assignment
  riders               Show every rider status change
  map                  Show the ASCII map
  tick [n]             Advance simulated time by n ticks (default 1)
  history              Show commands entered this session
  help                 Show this help
  quit | exit          Exit the program
Shortcuts: s, st, o, r, m, t, h, ?, q, e, hist, !! (repeat last command)"""

    def __init__(self, system, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: The SystemManager controlling the simulation.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print output.
        """
        self.system = system
        self.orders = OrderManager()
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.history = []
        self._input = input_func
        self._out = output_func
        self._commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Parsing and validation
    # ------------------------------------------------------------------
    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens and return them as integers.

        Raises:
            InputError: If the count, type or range of a token is invalid.
        """
        if len(tokens) != 4:
            raise InputError(
                f"expected 4 integers but got {len(tokens)}. "
                "Format: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise InputError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise InputError(f"coordinate {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def _prompt_coordinates(self):
        """Ask the user for the four coordinates on a separate line."""
        self._out(
            f"Enter restaurant_x restaurant_y customer_x customer_y (0-{MAP_SIZE}):"
        )
        return self._input("coords> ").split()

    def _remember(self, line):
        """Store a command in the session history and readline history."""
        self.history.append(line)
        if len(self.history) > HISTORY_LIMIT:
            del self.history[0]
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - platform dependent
                logger.debug("readline history unavailable")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until the user quits or input ends."""
        self._out("Food delivery dispatch simulator. Type 'help' for commands.")
        last = None
        while self.system.running:
            try:
                line = self._input("dispatch> ")
            except EOFError:
                self._out("")
                break
            except KeyboardInterrupt:
                self._out("\nUse 'quit' to exit.")
                continue

            line = line.strip()
            if line == "!!":
                if last is None:
                    self._out("No previous command to repeat.")
                    continue
                line = last
                self._out(f"Repeating: {line}")
            if not line:
                continue
            self._remember(line)
            last = line
            if not self.execute(line):
                break

    def execute(self, line):
        """Execute a single command line.

        Returns:
            False if the program should stop, True otherwise.
        """
        parts = line.strip().split()
        if not parts:
            return True
        name = self.ALIASES.get(parts[0].lower(), parts[0].lower())
        args = parts[1:]
        handler = self._commands.get(name)
        if handler is None:
            self._out(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
            return True
        try:
            result = handler(args)
        except InputError as exc:
            self._out(f"Input error: {exc}. Please try again.")
            return True
        except DispatchError as exc:
            self._out(f"Dispatch error: {exc}.")
            return True
        except Exception:  # Error recovery: keep the simulator running.
            logger.exception("Unexpected error while running '%s'", line)
            self._out("An unexpected error occurred; the system state was kept.")
            return True
        return result is not False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _build_route(self, rider, order):
        """Return the polyline: rider -> restaurant -> customer."""
        start = rider.position
        pickup = self.planner.plan(start, order.res_pos)
        delivery = self.planner.plan(order.res_pos, order.cus_pos)
        return [start] + pickup + delivery

    def _riders(self):
        """Return the current rider list."""
        return globalvar.get_value("riders", [])

    def _active_orders(self):
        """Return orders that are not completed."""
        return [o for o in self.orders.list_orders() if o.status != STATUS_COMPLETED]

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Submit a new order and show the assignment and route map."""
        tokens = list(args) if args else self._prompt_coordinates()
        values = self.parse_coordinates(tokens)
        order, rider, is_new = self.orders.submit(values)

        route = self._build_route(rider, order)
        length = PathPlanner.route_length(route)
        est_ticks = PathPlanner.estimate_ticks(length, rider.speed)
        self._out(
            self.display.render_assignment(
                order, rider, is_new, length, est_ticks, self.system.funds
            )
        )
        self._out(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args):
        """Show system funds, riders and active orders."""
        issues = self.system.check_consistency()
        self._out(
            self.display.render_status(
                self.system.funds,
                self.system.current_tick,
                self._riders(),
                self._active_orders(),
            )
        )
        if issues:
            self._out("Consistency warnings:")
            for issue in issues:
                self._out(f"  - {issue}")

    def cmd_orders(self, args):
        """Show details for all orders."""
        self._out(self.display.render_orders(self.orders.list_orders()))

    def cmd_riders(self, args):
        """Show the status-change log of every rider."""
        self._out(self.display.render_rider_log(self._riders()))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        self._out(self.display.render_map(self._riders(), self._active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation clock by the requested number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer tick count") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise InputError(
                    f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}"
                )
        now = self.system.tick(count)
        riders = self._riders()
        busy = sum(1 for r in riders if r.state != 0)
        self._out(
            f"Advanced {count} tick(s); simulated time is now {now}. "
            f"Busy riders: {busy}/{len(riders)}, "
            f"active orders: {len(self._active_orders())}."
        )

    def cmd_history(self, args):
        """List commands entered during this session."""
        if not self.history:
            self._out("No commands entered yet.")
            return
        for index, line in enumerate(self.history, start=1):
            self._out(f"{index:>4}  {line}")

    def cmd_help(self, args):
        """Show the command help text."""
        self._out(self.HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the simulation and leave the program."""
        self.system.stop()
        self._out("Goodbye.")
        return False
