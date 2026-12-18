"""Command parsing, input validation and the interactive command loop."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner, cell_indices, to_cell_center
from system import SystemManager

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order. Restaurant and customer coordinates (0-800).
                       Without arguments you are prompted for them.
  status               Show funds, simulated time, and every rider's state and orders.
  orders               Show all orders with distance, time taken and assigned rider.
  riders               Show every rider's status-change log.
  map                  Show the 8x8 ASCII map.
  save [file]          Save configuration, riders and orders to a JSON file.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, h, q, x. Type '!!' to repeat the last command."""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers.

    Attributes:
        system: The SystemManager being controlled.
        display: Renderer for maps and tables.
        command_history: Previously entered commands, oldest first.
    """

    def __init__(
        self,
        system: SystemManager,
        display: Optional[DisplayManager] = None,
        reader: Optional[Callable[[str], str]] = None,
        output: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: System to control.
            display: Display manager; a default one is created when None.
            reader: Function used to read a line (defaults to input).
            output: Function used to print text (defaults to print).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.reader = reader or input
        self.output = output or print
        self.command_history: List[str] = []
        self._history_limit = int(system.config.get("command_history_size", 100))
        self._handlers: Dict[str, Callable[[Sequence[str]], Optional[bool]]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    @staticmethod
    def validate_coordinates(values: Sequence[int]) -> None:
        """Ensure every coordinate lies in the range 0-800.

        Args:
            values: Integer coordinates.

        Raises:
            ValueError: If any coordinate is out of range.
        """
        for value in values:
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"Coordinate {value} is out of range 0-{MAP_SIZE}.")

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Convert four tokens into validated integer coordinates.

        Args:
            tokens: Four strings: restaurant x, y and customer x, y.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(f"Expected 4 coordinates (restaurant x y, customer x y), got {len(tokens)}.")
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer coordinate.")
        InputManager.validate_coordinates(values)
        return values

    @staticmethod
    def parse_command(line: str):
        """Split a command line into a canonical name and arguments.

        Args:
            line: Raw input line.

        Returns:
            Tuple of (command name, argument list).
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        return ALIASES.get(name, name), tokens[1:]

    def record_command(self, line: str) -> None:
        """Append a command to the history, respecting the size limit.

        Args:
            line: Command text.
        """
        self.command_history.append(line)
        if len(self.command_history) > self._history_limit:
            del self.command_history[: len(self.command_history) - self._history_limit]

    def _expand_history(self, line: str) -> str:
        """Expand the '!!' shortcut to the previous command.

        Args:
            line: Raw input line.

        Returns:
            The line itself, or the previous command for '!!'.

        Raises:
            ValueError: If there is no previous command.
        """
        if line.strip() == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat.")
            return self.command_history[-1]
        return line

    def handle(self, line: str) -> bool:
        """Process one input line.

        Args:
            line: Raw input line.

        Returns:
            False if the program should stop, True otherwise.
        """
        line = line.strip()
        if not line:
            return True
        try:
            line = self._expand_history(line)
        except ValueError as exc:
            self.output(f"Error: {exc}")
            return True
        self.record_command(line)
        name, args = self.parse_command(line)
        handler = self._handlers.get(name)
        if handler is None:
            self.output(f"Unknown command '{name}'. Type 'help' for the command list.")
            return True
        try:
            result = handler(args)
        except ValueError as exc:
            self.output(f"Input error: {exc}")
            return True
        except Exception as exc:  # Keep the system running after unexpected errors.
            logger.exception("Command '%s' failed", name)
            self.output(f"Unexpected error: {exc}. The system state was preserved.")
            return True
        return result is not False

    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        self.output("Food delivery dispatch simulator. Type 'help' for commands.")
        while globalvar.get_value("is_running", True):
            try:
                line = self.reader("> ")
            except EOFError:
                self.output("")
                globalvar.set_value("is_running", False)
                break
            except KeyboardInterrupt:
                self.output("\nUse 'quit' to exit.")
                continue
            if not self.handle(line):
                break

    def _prompt_coordinates(self) -> List[str]:
        """Ask the user for four coordinates.

        Returns:
            Tokens entered by the user.

        Raises:
            ValueError: If the user enters nothing.
        """
        text = self.reader("Enter restaurant x y and customer x y (e.g. 100 200 700 600): ")
        tokens = text.replace(",", " ").split()
        if not tokens:
            raise ValueError("No coordinates given.")
        return tokens

    def cmd_start(self, args: Sequence[str]) -> None:
        """Create and assign an order, then run until it is delivered.

        Args:
            args: Optional four coordinate tokens.

        Raises:
            ValueError: If coordinates are invalid.
        """
        tokens = list(args) if args else self._prompt_coordinates()
        values = self.parse_coordinates(tokens)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        order, new_riders, rider = self.system.submit_order(restaurant, customer)
        rest_center = to_cell_center(restaurant)
        cust_center = to_cell_center(customer)

        self.output(f"Order #{order.id} created at tick {order.start_time}.")
        self.output(
            f"  Restaurant: input {restaurant} -> grid center {rest_center} "
            f"(cell {cell_indices(rest_center)})"
        )
        self.output(
            f"  Customer:   input {customer} -> grid center {cust_center} "
            f"(cell {cell_indices(cust_center)})"
        )
        if new_riders:
            added = ", ".join(f"#{rider_obj.rider_id}" for rider_obj in new_riders)
            self.output(f"  New rider added: {added}")
        else:
            self.output("  No new rider added.")

        if rider is None:
            self.output(f"  No rider is available yet; order #{order.id} is queued.")
        else:
            waypoints = self.system.plan_trip(rider, order)
            length = PathPlanner.route_length(rider.pos, waypoints)
            ticks = math.ceil(length / rider.speed) if length else 0
            self.output(
                f"  Assigned to Rider #{rider.rider_id} | speed {rider.speed} units/tick | "
                f"estimated {ticks} ticks ({length} units)"
            )
            self.output(self.display.render_route(rider.pos, waypoints, rest_center, cust_center))

        delivered, elapsed = self.system.run_until_delivered(order)
        if delivered:
            self.output(
                f"  Order #{order.id} delivered after {elapsed} ticks "
                f"(distance {order.distance:.0f} units, rider #{order.rider_id})."
            )
        else:
            self.output(
                f"  Order #{order.id} not delivered within {elapsed} ticks; it remains active."
            )

    def cmd_status(self, args: Sequence[str]) -> None:
        """Print funds, time, rider states and the current map.

        Args:
            args: Ignored.
        """
        self.output(
            self.display.render_status(self.system.funds, self.system.current_tick, self.system.riders)
        )
        self.output(self.display.render_map(self.system.riders, self.system.order_manager.orders))

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Print the order table.

        Args:
            args: Ignored.
        """
        self.output(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Print every rider's status-change log.

        Args:
            args: Ignored.
        """
        self.output(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: Sequence[str]) -> None:
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        self.output(self.display.render_map(self.system.riders, self.system.order_manager.orders))

    def cmd_save(self, args: Sequence[str]) -> None:
        """Save the state to JSON.

        Args:
            args: Optional destination file name.

        Raises:
            ValueError: If the file cannot be written.
        """
        try:
            path = self.system.save_state(args[0] if args else None)
        except OSError as exc:
            raise ValueError(f"Could not save state: {exc}")
        self.output(f"State saved to {path}.")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Print the command help.

        Args:
            args: Ignored.
        """
        self.output(HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> bool:
        """Stop the main loop.

        Args:
            args: Ignored.

        Returns:
            False to signal the loop to stop.
        """
        globalvar.set_value("is_running", False)
        self.output("Goodbye.")
        return False
