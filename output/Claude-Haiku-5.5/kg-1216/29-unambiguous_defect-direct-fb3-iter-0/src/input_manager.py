"""Command parsing, validation and dispatch for the interactive console."""

import logging

import config
import globalvar
import persistence
from order import validate_coordinates

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Create an order (restaurant then customer grid point, 0-800).
                        Prompts for the four integers when none are given.
  status (st)           Show system funds and every rider's state and orders.
  orders (o)            Show details of all orders.
  riders (r)            Show the status-change log of every rider.
  map (m)               Show the ASCII map with riders and active orders.
  wait N (w)            Advance the simulation by N ticks (1-1000).
  save [path]           Save the state to JSON (default dispatch_state.json).
  load [path]           Load the state from JSON.
  help (h, ?)           Show this help.
  quit (q) / exit (x)   Leave the program.
Each main-loop iteration (including an empty line) advances the simulation by one tick."""

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "wait",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


def parse_coordinates(tokens):
    """Parse four command-line tokens into validated integer coordinates.

    Args:
        tokens: List of string tokens.

    Returns:
        List of four ints in the range 0-800.

    Raises:
        ValueError: With a user-facing message when the input is invalid.
    """
    if len(tokens) != 4:
        raise ValueError(f"expected 4 integers but got {len(tokens)}: "
                         "restaurant_x restaurant_y customer_x customer_y")
    values = []
    for token in tokens:
        try:
            values.append(int(token))
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
    return validate_coordinates(values)


class InputManager:
    """Parses user commands and produces textual responses.

    Args:
        system: SystemManager instance.
        order_manager: OrderManager instance.
        display: DisplayManager instance.
        input_func: Callable used to prompt for extra input (for ``start``).
    """

    def __init__(self, system, order_manager, display, input_func=input):
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self._input = input_func

    def handle(self, line):
        """Execute one command line and return the text to display.

        Args:
            line: Raw input line.

        Returns:
            Output text (may be an empty string).
        """
        tokens = line.strip().split()
        if not tokens:
            return ""
        command = tokens[0].lower()
        command = ALIASES.get(command, command)
        args = tokens[1:]
        handler = getattr(self, f"_cmd_{command}", None)
        if handler is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
        try:
            return handler(args)
        except Exception as exc:  # noqa: BLE001 - report and recover
            logger.exception("Command '%s' failed", command)
            return f"Error while running '{command}': {exc}"

    def _cmd_help(self, args):
        return HELP_TEXT

    def _cmd_start(self, args):
        if not args:
            args = self._input("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        try:
            coords = parse_coordinates(args)
        except ValueError as exc:
            return f"Input error: {exc}"
        try:
            order, rider, recruited = self.order_manager.dispatch(coords)
        except (ValueError, LookupError, RuntimeError) as exc:
            return f"Order rejected: {exc}"

        lines = [
            f"Order #{order.id} created at tick {order.start_tick}.",
            f"Restaurant grid point: {order.res_pos}",
            f"Customer grid point: {order.cus_pos}",
        ]
        if recruited:
            new_rider = self.system.riders[-1]
            lines.append(f"New rider added: yes (Rider #{new_rider.rider_id}, "
                         f"cost {config.RECRUIT_COST})")
        else:
            lines.append("New rider added: no")
        lines.append(f"Assigned to Rider #{rider.rider_id}: speed {rider.speed} units/tick, "
                     f"estimated {rider.estimated_ticks()} ticks, "
                     f"route length {rider.remaining_distance()} units, "
                     f"state {rider.state_name()}")
        lines.append("Route map:")
        lines.append(self.display.render_map(route=rider.planned_points()))
        return "\n".join(lines)

    def _cmd_status(self, args):
        return self.display.status_report(self.system.funds, self.system.riders,
                                          self.system.tick_count)

    def _cmd_orders(self, args):
        return self.display.orders_report(globalvar.get_value("orders", []) or [])

    def _cmd_riders(self, args):
        return self.display.riders_report(self.system.riders)

    def _cmd_map(self, args):
        return self.display.render_map()

    def _cmd_wait(self, args):
        if len(args) != 1:
            return "Usage: wait N"
        try:
            count = int(args[0])
        except ValueError:
            return f"'{args[0]}' is not an integer"
        if not 1 <= count <= 1000:
            return "N must be between 1 and 1000"
        for _ in range(count):
            self.system.tick()
        return f"Advanced {count} tick(s); current tick is {self.system.tick_count}."

    def _cmd_save(self, args):
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            persistence.save_state(path)
        except OSError as exc:
            return f"Could not save to '{path}': {exc}"
        return f"State saved to '{path}'."

    def _cmd_load(self, args):
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            persistence.load_state(path)
        except (OSError, ValueError, KeyError) as exc:
            return f"Could not load '{path}': {exc}"
        return f"State loaded from '{path}' (tick {self.system.tick_count})."

    def _cmd_quit(self, args):
        self.system.stop()
        return "Goodbye."

    def _cmd_exit(self, args):
        return self._cmd_quit(args)
