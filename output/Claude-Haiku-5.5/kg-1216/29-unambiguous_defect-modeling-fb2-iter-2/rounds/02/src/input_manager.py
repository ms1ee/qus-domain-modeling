"""Command parsing, input validation and dispatch for the console."""

import logging
import math
import re

import config as app_config
import grid
from display import DisplayManager
from path_planner import PathPlanner

try:  # Enables arrow-key editing and history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger("dispatch.input")

MAX_HISTORY = 200
MAX_TICKS_PER_COMMAND = 1000

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "exit",
    "hist": "history",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order: restaurant x y, then customer x y (0-800).
                       Prompts for the four integers if not given.
  status               Show system funds, rider states and order lists.
  orders               Show all orders with timing and rider data.
  riders               Show every recorded rider status change.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance simulated time by n ticks (default 1).
  <Enter>              Empty line advances simulated time by one tick.
  save [file]          Save configuration, riders and orders as JSON.
  history              Show command history.
  !! / !n              Repeat the last command / the n-th command in history.
  help                 Show this help text.
  quit | exit          Leave the program.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick w=save h=help q=quit
"""


def _split_tokens(text):
    """Split free text into tokens, ignoring brackets, commas and parentheses."""
    return re.sub(r"[\[\](),]", " ", text).split()


class InputManager:
    """Parses user commands and drives the system.

    Attributes:
        system: The SystemManager being controlled.
        order_manager: The OrderManager that tracks orders.
        display: DisplayManager used for output.
        planner: PathPlanner used for route previews.
        command_history: List of commands entered this session.
    """

    def __init__(self, system, order_manager, display=None, planner=None):
        """Create the input manager bound to the system and order manager."""
        self.system = system
        self.order_manager = order_manager
        self.display = display or DisplayManager()
        self.planner = planner or PathPlanner()
        self.command_history = []
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def read_command(self, prompt="dispatch> "):
        """Read one line of user input.

        Raises:
            EOFError, KeyboardInterrupt: Propagated to the main loop.
        """
        return input(prompt)

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens and return them as integers.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers [restaurant_x, restaurant_y, customer_x,
            customer_y].

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer")
            if not grid.is_valid_coordinate(value):
                raise ValueError(
                    f"coordinate {value} is outside the range 0-{grid.MAP_SIZE}"
                )
            values.append(value)
        return values

    def handle(self, line):
        """Process one line of input.

        Args:
            line: Raw text entered by the user.

        Returns:
            True while the system is still running, False after quit.
        """
        text = (line or "").strip()
        if not text:
            self._advance(1)
            return self.system.running_state

        if text == "!!" or re.fullmatch(r"!\d+", text):
            text = self._recall(text)
            if text is None:
                return self.system.running_state

        self._remember(text)
        parts = text.split()
        name = ALIASES.get(parts[0].lower(), parts[0].lower())
        handler = self._handlers.get(name)
        if handler is None:
            print(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return self.system.running_state
        try:
            handler(parts[1:])
        except ValueError as exc:
            print(f"Input error: {exc}. Please try again.")
        except Exception:
            logger.exception("Command '%s' failed", text)
            print("Unexpected error while running the command; system state was preserved.")
        return self.system.running_state

    def _remember(self, text):
        """Append a command to history, keeping the list bounded."""
        self.command_history.append(text)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[: len(self.command_history) - MAX_HISTORY]

    def _recall(self, text):
        """Resolve '!!' or '!n' to a command from history."""
        if not self.command_history:
            print("No command history yet.")
            return None
        if text == "!!":
            return self.command_history[-1]
        index = int(text[1:])
        if 1 <= index <= len(self.command_history):
            return self.command_history[index - 1]
        print(f"History entry {index} does not exist.")
        return None

    def _advance(self, count):
        """Advance simulated time and report the new tick."""
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current time: {self.system.simulated_time}")

    def cmd_start(self, args):
        """Create an order and assign it to a rider, showing the route."""
        if args:
            tokens = _split_tokens(" ".join(args))
        else:
            tokens = _split_tokens(
                self.read_command("Enter restaurant x y and customer x y: ")
            )
        rx, ry, cx, cy = self.parse_coordinates(tokens)
        self._start_order(rx, ry, cx, cy)

    def _start_order(self, rx, ry, cx, cy):
        """Create, recruit for and assign an order, then print the preview."""
        order = self.order_manager.create_order((rx, ry), (cx, cy))
        rider_added = self.system.ensure_capacity()
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.order_manager.reject_order(order)
            raise ValueError("no rider is available and funds are insufficient to recruit one")

        rider_leg = self.planner.plan(rider.position, order.restaurant_pos)
        delivery_leg = self.planner.plan(order.restaurant_pos, order.customer_pos)
        route = rider_leg + delivery_leg[1:]
        distance = self.planner.path_length(route)
        speed = max(1, rider.speed)
        eta = math.ceil(distance / speed)

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant (grid): ({order.restaurant_x}, {order.restaurant_y})")
        print(f"Customer (grid):   ({order.customer_x}, {order.customer_y})")
        if rider_added:
            print(f"New rider added: Yes (rider #{rider.rider_id}). Funds: {self.system.funds}")
        else:
            print("New rider added: No")
        print(
            f"Assigned rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"route distance {distance}, estimated time {eta} tick(s) "
            f"(excluding any queued orders)."
        )
        print("Route: " + " -> ".join(f"({x},{y})" for x, y in route))
        print(self.display.render_map(self.system.riders, self.order_manager.active_orders(), route))

    def cmd_status(self, args):
        """Print the system snapshot."""
        print(self.display.render_status(self.system, self.system.riders))

    def cmd_orders(self, args):
        """Print the order table."""
        print(self.display.render_orders(self.order_manager.orders))

    def cmd_riders(self, args):
        """Print every rider's recorded status changes."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map with current rider positions."""
        print(self.display.render_map(self.system.riders, self.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance simulated time by the requested number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        self._advance(count)

    def cmd_save(self, args):
        """Save the current state to a JSON snapshot file."""
        path = args[0] if args else self.system.config.get(
            "snapshot_file", app_config.DEFAULT_CONFIG["snapshot_file"]
        )
        try:
            app_config.save_snapshot(path, self.system, self.order_manager.orders,
                                     self.system.riders)
        except OSError as exc:
            print(f"Could not save snapshot to '{path}': {exc}")
            return
        print(f"Snapshot saved to '{path}'.")

    def cmd_history(self, args):
        """Print the numbered command history."""
        if not self.command_history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        print("Shutting down the dispatch simulator. Goodbye.")
