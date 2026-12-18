"""Command-line interaction: parsing, validation and dispatch of commands."""

import logging

try:  # Optional: enables arrow-key history on supporting platforms.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

from display import DisplayManager
from rider import STATE_NAMES  # noqa: F401  (kept for consumers of this module)
from system import RIDER_RECRUIT_COST

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = 800
MAX_MANUAL_TICKS = 1000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer grid position)
                       and run the simulation until it is delivered.
  status (s)           Show funds, time, riders and their orders.
  orders (o)           Show details of all orders.
  riders (r)           Show the status change history of all riders.
  map (m)              Show the ASCII map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history              Show command history.
  !! / !n              Repeat the last command / the n-th command in history.
  check                Run system state consistency checks.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
"""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system: The ``SystemManager`` being controlled.
        display: The ``DisplayManager`` used for output.
        command_history: Every command entered, in order.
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
        "x": "exit",
    }

    def __init__(self, system, display=None, input_func=input, output_func=print) -> None:
        """Create the input manager.

        Args:
            system: The ``SystemManager`` to control.
            display: Optional ``DisplayManager``; created when omitted.
            input_func: Function used to read lines (injectable for tests).
            output_func: Function used to write lines.
        """
        self.system = system
        self.display = display if display is not None else DisplayManager(system)
        self.command_history = []
        self._input = input_func
        self._output = output_func
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "check": self._cmd_check,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive loop until the system stops running."""
        self._output("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._input("dispatch> ")
            except EOFError:
                self._output("")
                break
            except KeyboardInterrupt:
                self._output("\nInterrupted. Type 'quit' to exit.")
                continue
            self.handle_line(line)

    @staticmethod
    def parse_coordinates(tokens) -> list:
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings.

        Returns:
            List of four integers in the range 0-800.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer")
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"Coordinate {value} out of range {MIN_COORD}-{MAX_COORD}"
                )
            values.append(value)
        return values

    def handle_line(self, line: str) -> None:
        """Process one line of user input.

        Args:
            line: Raw input line.
        """
        line = line.strip()
        if not line:
            return
        if line == "!!" or (line.startswith("!") and line[1:].isdigit()):
            resolved = self._resolve_history(line)
            if resolved is None:
                return
            line = resolved
            self._output(f"Repeating: {line}")
        self.command_history.append(line)
        parts = line.split()
        command = self.ALIASES.get(parts[0].lower(), parts[0].lower())
        handler = self._handlers.get(command)
        if handler is None:
            self._output(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
            return
        try:
            handler(parts[1:])
        except ValueError as exc:
            self._output(f"Error: {exc}")
        except Exception:  # pragma: no cover - defensive
            logger.exception("Unexpected error executing '%s'", line)
            self._output("Unexpected error occurred; system state preserved.")

    def _resolve_history(self, line: str):
        """Resolve ``!!`` or ``!n`` to a previous command.

        Returns:
            The command string, or None if it cannot be resolved.
        """
        if not self.command_history:
            self._output("No command history available.")
            return None
        if line == "!!":
            return self.command_history[-1]
        index = int(line[1:])
        if not 1 <= index <= len(self.command_history):
            self._output(f"History entry {index} does not exist.")
            return None
        return self.command_history[index - 1]

    # ----- command handlers -------------------------------------------
    def _cmd_start(self, args) -> None:
        """Create an order, assign a rider and simulate its delivery."""
        tokens = args
        if not tokens:
            raw = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            tokens = raw.split()
        rx, ry, cx, cy = self.parse_coordinates(tokens)
        order, recruited = self.system.submit_order((rx, ry), (cx, cy))
        self._output(
            f"Order #{order.id}: restaurant grid centre {order.restaurant}, "
            f"customer grid centre {order.customer}"
        )
        if recruited:
            self._output(
                f"New rider recruited: {recruited} (cost {RIDER_RECRUIT_COST} each). "
                f"Funds now {self.system.funds}."
            )
        if order.rider_id is None:
            self._output(
                f"No rider available (funds {self.system.funds}). "
                f"Order #{order.id} is pending."
            )
            return
        rider = self.system.find_rider(order.rider_id)
        self._output(f"Assigned to rider #{order.rider_id}.")
        route = self.system.run_until_order_complete(order)
        self._output(self.display.render_route(route, rider, order))
        if order.status == "completed":
            self._output(
                f"Order #{order.id} delivered at tick {order.completion_time} "
                f"(time taken {order.time_taken} ticks, distance {order.distance:.0f}, "
                f"efficiency {order.efficiency:.2f} units/tick)."
            )
        else:
            self._output(f"Order #{order.id} is still in progress.")

    def _cmd_status(self, args) -> None:
        """Print the system status snapshot."""
        self._output(self.display.render_status())

    def _cmd_orders(self, args) -> None:
        """Print details of all orders."""
        self._output(self.display.render_orders())

    def _cmd_riders(self, args) -> None:
        """Print the status change history of all riders."""
        self._output(self.display.render_riders())

    def _cmd_map(self, args) -> None:
        """Print the ASCII map."""
        self._output(self.display.render_map())

    def _cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= MAX_MANUAL_TICKS:
            raise ValueError(f"tick count must be between 1 and {MAX_MANUAL_TICKS}")
        for _ in range(count):
            self.system.tick()
        self._output(
            f"Advanced {count} tick(s). Simulated time: {self.system.simulated_time}"
        )

    def _cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.command_history:
            self._output("No command history.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._output(f"{index:>4}  {entry}")

    def _cmd_check(self, args) -> None:
        """Run consistency checks and report the result."""
        issues = self.system.check_consistency()
        if not issues:
            self._output("System state is consistent.")
        else:
            for issue in issues:
                self._output(f"Issue: {issue}")

    def _cmd_help(self, args) -> None:
        """Print the command help."""
        self._output(HELP_TEXT)

    def _cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.running = False
        self._output("Goodbye.")
