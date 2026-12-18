"""Command parsing, validation and dispatch for the command-line interface."""

import logging
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from globalvar import get_value
from order_model import MAP_MAX, MAP_MIN

logger = logging.getLogger(__name__)

MAX_HISTORY = 200
MAX_TICKS_PER_COMMAND = 10000

SHORTCUTS: Dict[str, str] = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order: restaurant (rx, ry) and customer (cx, cy), 0-800.
                       Prompts for the four integers if they are not given.
  status   (s)         Show system funds, riders and their orders.
  orders   (o)         Show all orders with time, distance and rider.
  riders   (r)         Show the status-change log of every rider.
  map      (m)         Show the ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  history              Show recent commands. Use !! to repeat the last, !n for entry n.
  help     (h, ?)      Show this help.
  quit     (q)         Exit the program (also: exit / x).
"""


class InputManager:
    """Parses user commands, validates them and produces textual output.

    Attributes:
        system: The SystemManager that executes commands.
        display: The DisplayManager used for rendering.
        command_history: Previously entered commands (most recent last).
        input_func: Callable used to prompt for missing input.
    """

    def __init__(
        self,
        system: Any,
        display: Optional[DisplayManager] = None,
        input_func: Callable[[str], str] = input,
    ) -> None:
        """Create the input manager.

        Args:
            system: A SystemManager instance.
            display: Optional DisplayManager; a default is created if omitted.
            input_func: Function used to read additional input lines.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.input_func = input_func
        self.command_history: List[str] = []

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw input line into a lower-case command and arguments.

        Commas are treated as whitespace, so ``100,200`` parses as two tokens.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        return tokens[0].lower(), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Convert four tokens into validated integer coordinates.

        Args:
            tokens: Exactly four strings representing integers in [0, 800].

        Returns:
            The list ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: On wrong count, non-integer input, or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"Expected 4 integers (restaurant x y, customer x y), got {len(tokens)}."
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer.") from None
            if not MAP_MIN <= value <= MAP_MAX:
                raise ValueError(
                    f"Coordinate {value} is out of range [{MAP_MIN}, {MAP_MAX}]."
                )
            values.append(value)
        return values

    def handle(self, line: str) -> str:
        """Process one input line and return the text to display.

        Args:
            line: Raw user input.

        Returns:
            The output text (may be empty).
        """
        line = (line or "").strip()
        if not line:
            return ""
        if line.startswith("!"):
            resolved = self._resolve_history(line)
            if resolved is None:
                return "Error: no matching command in history."
            line = resolved
            print(f"> {line}")

        self.command_history.append(line)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[: len(self.command_history) - MAX_HISTORY]

        cmd, args = self.parse_command(line)
        cmd = SHORTCUTS.get(cmd, cmd)
        handlers: Dict[str, Callable[[List[str]], str]] = {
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
        handler = handlers.get(cmd)
        if handler is None:
            return f"Unknown command '{cmd}'. Type 'help' for the command list."
        try:
            return handler(args)
        except ValueError as exc:
            logger.info("Input error: %s", exc)
            return f"Error: {exc}"
        except RuntimeError as exc:
            return f"Error: {exc}"
        except Exception:  # Recovery path: never crash the interactive loop.
            logger.exception("Unexpected error handling command %r", line)
            return "Unexpected internal error; the system state was preserved."

    def _resolve_history(self, line: str) -> Optional[str]:
        """Resolve ``!!`` or ``!n`` shortcuts against the command history."""
        if line == "!!":
            return self.command_history[-1] if self.command_history else None
        try:
            index = int(line[1:])
        except ValueError:
            return None
        if 1 <= index <= len(self.command_history):
            return self.command_history[index - 1]
        return None

    def _cmd_start(self, args: List[str]) -> str:
        """Handle ``start``: validate coordinates, dispatch and show the route."""
        if args:
            tokens = args
        else:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = self.input_func(prompt).replace(",", " ").split()
        values = self.parse_coordinates(tokens)
        rx, ry, cx, cy = values
        result = self.system.submit_order([rx, ry], [cx, cy])
        order = result["order"]
        if not result["success"]:
            return f"Order #{order.id} is pending: {result['message']}"
        rider = result["rider"]
        lines = [
            f"Order #{order.id} accepted.",
            f"Restaurant input ({rx}, {ry}) -> grid cell centre {order.restaurant}",
            f"Customer input ({cx}, {cy}) -> grid cell centre {order.customer}",
            f"New rider added: {'yes' if result['new_rider'] else 'no'}",
            f"Assigned rider: #{rider.rider_id} (speed {rider.speed}, "
            f"state {rider.state})",
            f"Funds: {self.system.funds}",
            self.display.render_route(result, self.system.riders),
        ]
        return "\n".join(lines)

    def _cmd_status(self, args: List[str]) -> str:
        """Handle ``status``."""
        return self.display.render_status(self.system)

    def _cmd_orders(self, args: List[str]) -> str:
        """Handle ``orders``."""
        return self.display.render_orders(get_value("orders", []))

    def _cmd_riders(self, args: List[str]) -> str:
        """Handle ``riders``."""
        return self.display.render_rider_logs(self.system.riders)

    def _cmd_map(self, args: List[str]) -> str:
        """Handle ``map``."""
        return self.display.render_map(
            riders=self.system.riders, orders=get_value("orders", [])
        )

    def _cmd_tick(self, args: List[str]) -> str:
        """Handle ``tick [n]``."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count.") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        for _ in range(count):
            self.system.tick()
        delivered = sum(1 for o in get_value("orders", []) if o.status == "completed")
        return (
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
            f"Funds: {self.system.funds}. Delivered orders: {delivered}."
        )

    def _cmd_history(self, args: List[str]) -> str:
        """Handle ``history``."""
        if not self.command_history:
            return "No commands in history."
        return "\n".join(
            f"{i:>3}  {cmd}" for i, cmd in enumerate(self.command_history, start=1)
        )

    def _cmd_help(self, args: List[str]) -> str:
        """Handle ``help``."""
        return HELP_TEXT

    def _cmd_quit(self, args: List[str]) -> str:
        """Handle ``quit`` / ``exit``."""
        self.system.shutdown()
        return "Exiting dispatch simulator. Goodbye."
