"""Command parsing, validation and the interactive command loop."""

import logging

from constants import DEFAULT_STATE_FILE, MAX_INPUT_COORD, MAX_TICKS_PER_COMMAND
from display import DisplayManager
from order import assign_order
from order_model import Order
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x/y, customer x/y, 0-1000).
                       Prompts for the values if none are given.
  status               Show system funds, riders and their orders.
  orders               Show details for every order.
  riders               Show the event log of every rider.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [file]          Save state to JSON (default dispatch_state.json).
  history              List command history.
  help                 Show this help.
  quit | exit          Leave the program.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick h=help q=quit
History:   !! repeats the last command, !n repeats entry n, !-n repeats n back.
"""


class InputManager:
    """Parses user commands and dispatches them to the system and display."""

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
        "exit": "quit",
        "hist": "history",
    }

    def __init__(self, system, display, input_func=input):
        """Create the input manager.

        Args:
            system: SystemManager instance to operate on.
            display: DisplayManager used for output formatting.
            input_func: Callable used to read lines (injectable for tests).
        """
        self.system = system
        self.display = display
        self.input_func = input_func
        self.command_history = []
        self.planner = PathPlanner()
        self._commands = {
            "help": self._cmd_help,
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "quit": self._cmd_quit,
        }

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinate(token):
        """Parse and validate one coordinate token.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"'{token}' is not an integer") from exc
        if not 0 <= value <= MAX_INPUT_COORD:
            raise ValueError(
                f"coordinate {value} is out of range 0-{MAX_INPUT_COORD}"
            )
        return value

    @staticmethod
    def _parse_count(token, label, maximum):
        """Parse a positive integer count within ``maximum``."""
        try:
            value = int(token)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be an integer") from exc
        if not 1 <= value <= maximum:
            raise ValueError(f"{label} must be between 1 and {maximum}")
        return value

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------
    def _expand_history(self, text):
        """Resolve history references such as !!, !3 and !-2."""
        if not self.command_history:
            raise ValueError("no command history yet")
        token = text[1:].strip()
        if token in ("", "!"):
            return self.command_history[-1]
        if token.lstrip("-").isdigit():
            index = int(token)
            position = len(self.command_history) + index if index < 0 else index - 1
            if 0 <= position < len(self.command_history):
                return self.command_history[position]
            raise ValueError(f"history entry {token} does not exist")
        raise ValueError(f"invalid history reference '{text}'")

    def process(self, line):
        """Process one input line and return the text to display.

        Args:
            line: Raw user input.

        Returns:
            Output text, or None if the line was blank.
        """
        try:
            text = (line or "").strip()
            if not text:
                return None
            if text.startswith("!"):
                text = self._expand_history(text)
            self.command_history.append(text)
            parts = text.split()
            name = parts[0].lower()
            name = self.ALIASES.get(name, name)
            handler = self._commands.get(name)
            if handler is None:
                return f"Unknown command '{parts[0]}'. Type 'help' for a list of commands."
            return handler(parts[1:])
        except ValueError as exc:
            return f"Input error: {exc}"
        except RuntimeError as exc:
            return f"Operation failed: {exc}"
        except Exception as exc:  # pylint: disable=broad-except
            LOGGER.exception("Unexpected error while processing %r", line)
            return f"Internal error: {exc}. The system state has been preserved."

    def run(self, output=print):
        """Run the interactive command loop until quit or end of input.

        Args:
            output: Callable used to print results.
        """
        output("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                output("Exiting.")
                break
            result = self.process(line)
            if result:
                output(result)
        self.system.shutdown()

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_help(self, _args):
        """Return the help text."""
        return HELP_TEXT

    def _cmd_start(self, args):
        """Create an order, recruit if needed, assign it and show its route."""
        labels = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")
        if args:
            if len(args) != 4:
                raise ValueError(
                    "'start' needs four integers: restaurant_x restaurant_y "
                    "customer_x customer_y"
                )
            raw = list(args)
        else:
            raw = [self.input_func(f"{label} (0-{MAX_INPUT_COORD}): ") for label in labels]
        rx, ry, cx, cy = (self.parse_coordinate(token) for token in raw)

        order = self.system.order_manager.create_order((rx, ry), (cx, cy))
        new_rider = self.system.maybe_recruit()
        rider = assign_order(order)
        if rider is None:
            order.status = Order.STATUS_REJECTED
            raise RuntimeError(
                f"order {order.id} rejected: no rider available and funds are "
                f"{self.system.funds}"
            )

        route = self.planner.route_for(
            (rider.x, rider.y),
            [order.restaurant_pos, order.customer_pos],
            rider.speed,
        )
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant grid cell: ({order.restaurant_x}, {order.restaurant_y})  "
            f"Customer grid cell: ({order.customer_x}, {order.customer_y})",
        ]
        if new_rider is not None:
            lines.append(
                f"New rider added: #{new_rider.rider_id} "
                f"(cost {self.system.config['recruit_cost']}, funds now {self.system.funds})"
            )
        else:
            lines.append(f"No new rider added (funds {self.system.funds}).")
        lines.append(
            f"Assigned to rider #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"status {rider.state}, active orders {rider.active_order_count()}"
        )
        lines.append(
            self.display.render_route(
                (rider.x, rider.y), route, self.system.riders,
                self.system.order_manager.orders, rider.speed,
            )
        )
        return "\n".join(lines)

    def _cmd_status(self, _args):
        """Show the system status snapshot."""
        return self.display.render_status(self.system)

    def _cmd_orders(self, _args):
        """Show the order table."""
        return self.display.render_orders(self.system.order_manager.orders)

    def _cmd_riders(self, _args):
        """Show the rider event log."""
        return self.display.render_rider_log(self.system.riders)

    def _cmd_map(self, _args):
        """Show the ASCII map."""
        return self.display.render_map(self.system.riders, self.system.order_manager.orders)

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self._parse_count(args[0], "tick count", MAX_TICKS_PER_COMMAND)
        before = self.system.completed_order_count()
        for _ in range(count):
            self.system.tick()
        delivered = self.system.completed_order_count() - before
        return (
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
            f"Orders delivered in this step: {delivered}."
        )

    def _cmd_save(self, args):
        """Save the state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save to {path}: {exc}") from exc
        return f"State saved to {path}."

    def _cmd_history(self, _args):
        """List previously entered commands."""
        if not self.command_history:
            return "No history yet."
        return "\n".join(
            f"{index:>3}: {command}" for index, command in enumerate(self.command_history, 1)
        )

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.shutdown()
        return "Goodbye."
