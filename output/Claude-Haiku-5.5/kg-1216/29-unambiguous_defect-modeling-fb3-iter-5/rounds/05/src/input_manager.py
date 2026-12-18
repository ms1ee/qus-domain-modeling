"""Command parsing, input validation, command history and dispatch."""

import logging
import math
import re

from constants import COORD_MAX, COORD_MIN, MAX_WAIT_TICKS
from display import DisplayManager  # noqa: F401  (documented dependency)
from path_planner import PathPlanner

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")


class ValidationError(ValueError):
    """Raised when user-supplied input is malformed or out of range."""


def split_tokens(text):
    """Split free text into tokens on whitespace and/or commas."""
    return [t for t in re.split(r"[\s,]+", text.strip()) if t]


def parse_coordinates(tokens):
    """Validate four coordinates ``restaurant_x restaurant_y customer_x customer_y``.

    Args:
        tokens: Sequence of string tokens.

    Returns:
        list[int]: The four integer coordinates.

    Raises:
        ValidationError: On wrong count, non-integer or out-of-range values.
    """
    if len(tokens) != 4:
        raise ValidationError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
            f"(got {len(tokens)})."
        )
    values = []
    for token in tokens:
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise ValidationError(f"'{token}' is not an integer.") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValidationError(
                f"coordinate {value} is out of range {COORD_MIN}-{COORD_MAX}."
            )
        values.append(value)
    return values


HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (n) Place an order: restaurant then customer, 0-800 each.
                           Without arguments you will be prompted.
  status               (s) Show funds, time, and every rider's state and orders.
  orders               (o) Show all orders with time, distance and rider.
  riders               (r) Show every recorded rider status change.
  map                  (m) Show the ASCII map with riders and active orders.
  wait [n]             (w) Advance the simulation by n ticks (default 1).
  help                 (h, ?) Show this help.
  quit / exit          (q, x) Save state and exit.
  !!                       Repeat the previous command.
"""


class InputManager:
    """Reads, validates and executes user commands.

    Attributes:
        command_history (list[str]): Every command entered, in order.
    """

    def __init__(self, system, order_manager, display):
        """Create an input manager bound to the simulator components.

        Args:
            system: ``SystemManager`` instance.
            order_manager: ``OrderManager`` instance.
            display: ``DisplayManager`` instance.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.planner = PathPlanner()
        self.command_history = []
        self._commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        self._shortcuts = {
            "n": "start", "s": "status", "o": "orders", "r": "riders",
            "m": "map", "w": "wait", "h": "help", "?": "help",
            "q": "quit", "x": "exit",
        }

    # ------------------------------------------------------------------
    # Reading and dispatching
    # ------------------------------------------------------------------
    def read_command(self, prompt="dispatch> "):
        """Read one command line, handling ``!!`` history recall.

        Args:
            prompt: Prompt string shown to the user.

        Returns:
            str: The command text (may be empty).

        Raises:
            EOFError, KeyboardInterrupt: Propagated to the caller.
        """
        raw = input(prompt).strip()
        if raw == "!!":
            if not self.command_history:
                print("No previous command.")
                return ""
            raw = self.command_history[-1]
        if raw:
            self.command_history.append(raw)
        return raw

    def dispatch(self, line):
        """Execute one command line and return the response text.

        Args:
            line: Raw command text.

        Returns:
            str: Response to show the user (may be empty).
        """
        parts = line.split()
        if not parts:
            return ""
        name = parts[0].lower()
        name = self._shortcuts.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            return f"Unknown command '{parts[0]}'. Type 'help' for the command list."
        try:
            return handler(parts[1:]) or ""
        except ValidationError as exc:
            return f"Input error: {exc}"
        except Exception:  # pylint: disable=broad-except
            logger.exception("Command '%s' failed", name)
            return "Unexpected error while executing the command; state preserved. See dispatch.log."

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _prompt_coordinates(self):
        """Prompt for four coordinates, allowing up to three attempts."""
        for _ in range(3):
            text = input("Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
            if text.strip().lower() in ("cancel", "c", ""):
                raise ValidationError("order entry cancelled.")
            tokens = split_tokens(text)
            try:
                parse_coordinates(tokens)
                return tokens
            except ValidationError as exc:
                print(f"Error: {exc}")
        raise ValidationError("too many invalid attempts; order entry cancelled.")

    def cmd_start(self, args):
        """Place an order, assign a rider and show the route map."""
        tokens = split_tokens(" ".join(args)) if args else self._prompt_coordinates()
        rx, ry, cx, cy = parse_coordinates(tokens)
        order = self.order_manager.create_order((rx, ry), (cx, cy))
        added = self.system.ensure_capacity()
        rider = self.order_manager.assign_order(order)
        if rider is None:
            self.order_manager.cancel_order(order)
            return (f"Order rejected: no rider available "
                    f"(funds={self.system.funds}, recruitment cost={self.system.recruitment_cost}).")

        leg1 = self.planner.route(rider.position, order.restaurant_pos)
        leg2 = self.planner.route(order.restaurant_pos, order.customer_pos)
        full_route = leg1 + leg2[1:]
        distance = self.planner.path_length(full_route)
        eta = math.ceil(distance / max(1, rider.speed))

        recruit_note = (f"New rider recruited: #{rider.rider_id} (funds now {self.system.funds})."
                        if added else "No new rider needed; existing rider assigned.")
        active = self.order_manager.active_orders()
        lines = [
            f"Order #{order.id} accepted at t={order.start_time}.",
            f"Restaurant grid point: {order.restaurant_pos}  cell: "
            f"{self.planner.grid_cell_of(*order.restaurant_pos)}",
            f"Customer grid point:   {order.customer_pos}  cell: "
            f"{self.planner.grid_cell_of(*order.customer_pos)}",
            recruit_note,
            f"Assigned rider: #{rider.rider_id} at {rider.position}, state={rider.state}, "
            f"speed={rider.speed} units/tick, queued orders={len(rider.orders)}",
            f"Route distance: {distance:.0f} units, estimated time: {eta} tick(s) "
            "(from the rider's current position; excludes orders queued ahead).",
            self.display.render_map(self.system.riders, active, route=full_route),
        ]
        return "\n".join(lines)

    def cmd_status(self, _args):
        """Show system funds, time and rider snapshot."""
        return self.display.render_status(self.system.funds, self.system.riders,
                                          self.system.simulated_time)

    def cmd_orders(self, _args):
        """Show every order and its details."""
        return self.display.render_orders(self.order_manager.all_orders())

    def cmd_riders(self, _args):
        """Show every recorded rider status change."""
        return self.display.render_rider_logs(self.system.riders)

    def cmd_map(self, _args):
        """Show the ASCII map."""
        return self.display.render_map(self.system.riders, self.order_manager.active_orders())

    def cmd_wait(self, args):
        """Advance the simulation by ``n`` ticks."""
        n = 1
        if args:
            try:
                n = int(args[0])
            except ValueError:
                raise ValidationError(f"'{args[0]}' is not an integer tick count.") from None
        if not 1 <= n <= MAX_WAIT_TICKS:
            raise ValidationError(f"tick count must be between 1 and {MAX_WAIT_TICKS}.")
        for _ in range(n):
            self.system.tick()
        return f"Advanced {n} tick(s); simulated time is now t={self.system.simulated_time}."

    def cmd_help(self, _args):
        """Show the command list."""
        return HELP_TEXT

    def cmd_quit(self, _args):
        """Request program termination."""
        self.system.stop()
        return "Exiting the dispatch simulator..."
