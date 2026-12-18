"""Command parsing, input validation and the interactive command loop."""

from __future__ import annotations

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

from order_model import snap_to_grid
from path_planner import PathPlanner, Point, route_length

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000)
  status               Show funds, riders and their order lists
  orders               Show details of all orders
  riders               Show status change log of all riders
  map                  Show the ASCII map
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save state to a JSON file
  history              Show command history
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s, st, o, r, m, t, sv, h, q, x, '!!' repeats last, '!n' runs entry n"""


class InputManager:
    """Reads commands, validates arguments and dispatches to handlers."""

    def __init__(
        self,
        system,
        display,
        reader: Optional[Callable[[str], str]] = None,
        writer: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager instance.
            display: The DisplayManager instance.
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print output (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.history: List[str] = []
        self._read = reader or input
        self._write = writer or print
        self._handlers: Dict[str, Callable[[List[str]], str]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        self._write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._read("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._write("")
                break
            output = self.process_line(line)
            if output:
                self._write(output)
        self._write("Goodbye.")

    def process_line(self, line: str) -> str:
        """Process a single input line and return the text to print.

        Errors are caught and reported so the loop can recover.
        """
        text = (line or "").strip()
        if not text:
            return ""
        if text.startswith("!"):
            expanded = self._expand_history(text)
            if expanded is None:
                return "Error: no matching command in history."
            text = expanded
        self.history.append(text)
        try:
            return self.dispatch(text)
        except Exception as exc:  # noqa: BLE001 - keep the program alive
            logger.exception("Command failed: %s", text)
            return f"Error: {exc}"

    def dispatch(self, text: str) -> str:
        """Execute a command line and return the output text."""
        tokens = text.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for a list."
        return handler(tokens[1:])

    def _expand_history(self, text: str) -> Optional[str]:
        """Resolve '!!' and '!n' shortcuts against the command history."""
        if text == "!!":
            return self.history[-1] if self.history else None
        index_text = text[1:]
        if index_text.isdigit():
            index = int(index_text)
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
        return None

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinate(token: str, label: str) -> int:
        """Parse and validate one coordinate value.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except (TypeError, ValueError):
            raise ValueError(f"{label} must be an integer, got '{token}'") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(
                f"{label} must be within {COORD_MIN}-{COORD_MAX}, got {value}"
            )
        return value

    def _parse_four(self, tokens: Sequence[str]) -> List[int]:
        """Validate four coordinate tokens."""
        labels = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")
        return [self.parse_coordinate(t, l) for t, l in zip(tokens, labels)]

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> str:
        """Create an order; prompts for coordinates when none are given."""
        if args and len(args) != 4:
            return "Usage: start [restaurant_x restaurant_y customer_x customer_y]"
        if not args:
            prompts = ["Restaurant x", "Restaurant y", "Customer x", "Customer y"]
            args = []
            for label in prompts:
                args.append(self._read(f"{label} (0-{COORD_MAX}): ").strip())
        values = self._parse_four(args)
        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])

        result = self.system.submit_order(res_pos, cus_pos)
        order = result["order"]
        rider = result["rider"]
        res_grid = (snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        cus_grid = (snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))

        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"Restaurant grid point: {res_grid}",
            f"Customer grid point  : {cus_grid}",
            f"New rider added      : {'yes' if result['new_rider'] else 'no'}",
        ]
        if rider is None:
            lines.append(
                "No rider available: order is pending (insufficient funds or no riders)."
            )
            return "\n".join(lines)

        planner = PathPlanner()
        legs = planner.plan_route(rider.position, [order.res_pos, order.cus_pos])
        total = route_length(rider.position, legs)
        estimate = math.ceil(total / rider.speed) if rider.speed > 0 else 0
        path: List[Point] = [rider.position] + legs
        lines.extend(
            [
                f"Assigned rider       : {rider.rider_id}",
                f"Rider speed          : {rider.speed} units/tick",
                f"Route length         : {total} units",
                f"Estimated time       : {estimate} tick(s) "
                "(excluding queued orders)",
                "Route map:",
                self.display.render_map(route=path),
            ]
        )
        return "\n".join(lines)

    def _cmd_status(self, args: List[str]) -> str:
        """Show the status snapshot."""
        return self.display.status_text()

    def _cmd_orders(self, args: List[str]) -> str:
        """Show all order details."""
        return self.display.orders_text()

    def _cmd_riders(self, args: List[str]) -> str:
        """Show rider status change logs."""
        return self.display.riders_text()

    def _cmd_map(self, args: List[str]) -> str:
        """Show the ASCII map."""
        return self.display.render_map()

    def _cmd_tick(self, args: List[str]) -> str:
        """Advance the simulation."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                return "Usage: tick [n] where n is a positive integer."
            if not 1 <= count <= 10000:
                return "Tick count must be between 1 and 10000."
        for _ in range(count):
            self.system.tick()
        return f"Advanced {count} tick(s). Current tick: {self.system.current_tick}"

    def _cmd_save(self, args: List[str]) -> str:
        """Save the state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        self.system.save_state(path)
        return f"State saved to {path}"

    def _cmd_history(self, args: List[str]) -> str:
        """Show command history."""
        if not self.history:
            return "History is empty."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self.history, 1))

    def _cmd_help(self, args: List[str]) -> str:
        """Show help text."""
        return HELP_TEXT

    def _cmd_quit(self, args: List[str]) -> str:
        """Stop the main loop."""
        self.system.is_running = False
        return ""
