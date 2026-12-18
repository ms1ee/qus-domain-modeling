"""Input manager: command parsing, validation, history and the main tick loop."""

import logging
import math

from config import COORD_MAX, COORD_MIN, MAX_ADVANCE_TICKS
from display import DisplayManager
from path_planner import route_length

LOGGER = logging.getLogger(__name__)

PROMPT = "dispatch> "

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


def parse_coordinate(token):
    """Parse and range-check one coordinate token.

    Args:
        token: String token from user input.

    Returns:
        int: Integer coordinate in ``[COORD_MIN, COORD_MAX]``.

    Raises:
        ValueError: If the token is not an integer or is out of range.
    """
    try:
        value = int(token)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{token}' is not an integer.") from exc
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(f"Coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}.")
    return value


def parse_coordinates(tokens):
    """Parse four order coordinates ``restaurant_x restaurant_y customer_x customer_y``.

    Args:
        tokens: List of string tokens.

    Returns:
        tuple[int, int, int, int]: Validated coordinates.

    Raises:
        ValueError: If the count or any value is invalid.
    """
    if len(tokens) != 4:
        raise ValueError(f"Expected 4 integers (restaurant x y, customer x y), got {len(tokens)}.")
    return tuple(parse_coordinate(token) for token in tokens)


class InputManager:
    """Reads commands, validates them, dispatches them and drives the tick loop.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for rendering.
        command_history: Entered commands in order.
    """

    def __init__(self, system, display=None, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: Optional DisplayManager.
            input_func: Optional replacement for ``input``.
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.command_history = []
        self._input = input_func or input
        self._output = output_func or print
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "load": self._cmd_load,
            "check": self._cmd_check,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }
        self._enable_readline()

    @staticmethod
    def _enable_readline():
        """Enable line editing and arrow-key history when readline is available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import,import-outside-toplevel
        except ImportError:
            LOGGER.debug("readline not available; history shortcuts only.")

    def _print(self, text):
        """Write text through the configured output function."""
        self._output(text)

    def run(self):
        """Run the main loop: read a command, execute it, then advance one tick."""
        self._print("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            if self.handle_line(line) and self.system.is_running:
                self._safe_tick()
        self.system.is_running = False
        self._print("Simulation ended.")

    def _safe_tick(self):
        """Advance the system by one tick, logging unexpected failures."""
        try:
            self.system.tick()
        except Exception:  # pylint: disable=broad-except
            LOGGER.exception("Unexpected failure during tick.")
            self._print("Internal error during tick; the system continues.")

    def handle_line(self, line):
        """Process one raw input line.

        Args:
            line: The text entered by the user.

        Returns:
            bool: True when the simulation should advance one tick afterwards.
        """
        text = (line or "").strip()
        if not text:
            return True
        if text == "!!":
            if not self.command_history:
                self._print("No previous command.")
                return False
            text = self.command_history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.command_history):
                self._print(f"No command #{index} in history.")
                return False
            text = self.command_history[index - 1]

        self.command_history.append(text)
        tokens = text.split()
        name = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return True
        try:
            return bool(handler(tokens[1:]))
        except Exception:  # pylint: disable=broad-except
            LOGGER.exception("Command '%s' failed.", text)
            self._print("Unexpected error while running the command; state preserved.")
            return True

    def _preview_route(self, rider, order):
        """Compute the route the assigned rider will follow for the order.

        Args:
            rider: Assigned rider.
            order: The new order.

        Returns:
            list[tuple[int, int]]: Waypoints starting at the rider's position.
        """
        planner = self.system.path_planner
        start = (rider.x, rider.y)
        leg_to_restaurant = planner.plan_route(start, order.restaurant_pos)
        leg_to_customer = planner.plan_route(order.restaurant_pos, order.customer_pos)
        return [start] + leg_to_restaurant + leg_to_customer

    def _cmd_start(self, args):
        """Handle ``start``: submit an order and show the assignment and route.

        Args:
            args: Optional four coordinate tokens; prompted when omitted.

        Returns:
            bool: True (the command takes one tick).
        """
        tokens = list(args) if args else self._input(
            "Restaurant x y, then customer x y: ").split()
        try:
            rx, ry, cx, cy = parse_coordinates(tokens)
        except ValueError as exc:
            self._print(f"Input error: {exc}")
            return True
        result = self.system.submit_order((rx, ry), (cx, cy))
        if result["error"]:
            self._print(f"Order not accepted: {result['error']}")
            return True
        order = result["order"]
        rider = result["rider"]
        route = self._preview_route(rider, order)
        self._print(self.display.render_order_result(order, rider, route, result["new_rider"]))
        return True

    def _cmd_status(self, _args):
        """Handle ``status``: print the system snapshot."""
        self._print(self.display.render_status(self.system))
        return True

    def _cmd_orders(self, _args):
        """Handle ``orders``: print the order table."""
        self._print(self.display.render_orders(self.system.order_manager.orders))
        return True

    def _cmd_riders(self, _args):
        """Handle ``riders``: print the rider status-change log."""
        self._print(self.display.render_rider_logs(self.system.riders))
        return True

    def _cmd_map(self, _args):
        """Handle ``map``: print the ASCII map."""
        self._print(self.display.render_map(
            self.system.riders, self.system.order_manager.active_orders()))
        return True

    def _cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation by ``n`` ticks.

        Args:
            args: Optional count token (1..MAX_ADVANCE_TICKS).

        Returns:
            bool: False; the command already advanced time.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"'{args[0]}' is not an integer.")
                return True
        if not 1 <= count <= MAX_ADVANCE_TICKS:
            self._print(f"Tick count must be between 1 and {MAX_ADVANCE_TICKS}.")
            return True
        for _ in range(count):
            self._safe_tick()
        self._print(f"Advanced {count} tick(s); now at tick {self.system.current_tick}.")
        return False

    def _cmd_save(self, args):
        """Handle ``save [path]``: persist the state to JSON."""
        path = args[0] if args else self.system.settings["state_file"]
        try:
            self.system.save_state(path)
            self._print(f"State saved to {path}.")
        except OSError as exc:
            self._print(f"Could not save state: {exc}")
        return True

    def _cmd_load(self, args):
        """Handle ``load [path]``: restore state from JSON."""
        path = args[0] if args else self.system.settings["state_file"]
        try:
            self.system.load_state(path)
            self._print(f"State loaded from {path}.")
        except (OSError, ValueError) as exc:
            self._print(f"Could not load state: {exc}")
        return True

    def _cmd_check(self, _args):
        """Handle ``check``: run consistency checks and report the result."""
        problems = self.system.check_consistency()
        if not problems:
            self._print("System state is consistent.")
        else:
            self._print("Consistency problems found:")
            for problem in problems:
                self._print(f"  - {problem}")
        return True

    def _cmd_history(self, _args):
        """Handle ``history``: list previously entered commands."""
        if not self.command_history:
            self._print("No commands yet.")
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {command}")
        return True

    def _cmd_help(self, _args):
        """Handle ``help``: print the command reference."""
        self._print(self.display.render_help())
        return True

    def _cmd_quit(self, _args):
        """Handle ``quit``/``exit``: stop the main loop without advancing time."""
        self.system.is_running = False
        self._print("Goodbye.")
        return False
