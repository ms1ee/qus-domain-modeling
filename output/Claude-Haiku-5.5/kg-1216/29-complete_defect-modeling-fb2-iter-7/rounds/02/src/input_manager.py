"""Command parsing, validation and dispatch for the interactive console.

Commands:
    start [rx ry cx cy]  create an order (prompts if no coordinates given)
    status               system snapshot
    orders               order table
    riders               rider event log
    map                  ASCII map of riders and active orders
    tick [n]             advance the simulation by n ticks (default 1)
    history              list previous commands
    help                 show this help
    quit / exit          save state and leave

Shortcuts: s, st, o, r, m, t, h, ?, q, x, !! (repeat last), !n (repeat #n).
"""

from __future__ import annotations

import logging
import re
from typing import Callable, List, Optional, Sequence, Tuple

from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner

logger = logging.getLogger("dispatch.input")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status               Show funds, riders and their orders
  orders               Show all orders
  riders               Show every rider status change
  map                  Show the ASCII map
  tick [n]             Advance the simulation by n ticks (default 1)
  history              Show command history
  help                 Show this help
  quit | exit          Save state and exit
Shortcuts: s st o r m t h ? q x, !! repeats last command, !n repeats command n"""

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MAX_TICKS_PER_COMMAND = 1000


class InputManager:
    """Parses user commands and drives the SystemManager."""

    def __init__(self, system, display: DisplayManager,
                 reader: Optional[Callable[[str], str]] = None,
                 writer: Optional[Callable[[str], None]] = None) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager instance.
            display: The DisplayManager used for rendering.
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print output (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self.last_command: str = ""
        self._reader = reader or input
        self._writer = writer or print
        self.planner = PathPlanner()

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Textual tokens expected to hold 4 integers.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y customer_x customer_y), "
                f"got {len(tokens)}")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        self._writer("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._writer("")
                self.system.stop()
                break
            try:
                output = self.process(line)
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Unexpected error while processing command")
                output = f"Internal error recovered: {exc}"
            if output:
                self._writer(output)

    def process(self, line: str) -> str:
        """Process one command line and return the textual response.

        Args:
            line: Raw user input.

        Returns:
            Output text (may be empty).
        """
        text = (line or "").strip()
        if not text:
            return ""
        if text == "!!":
            if not self.last_command:
                return "No previous command to repeat."
            text = self.last_command
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.command_history):
                return f"No command #{index} in history."
            text = self.command_history[index - 1]

        self.command_history.append(text)
        self.last_command = text

        tokens = text.split()
        name = tokens[0].lower()
        name = ALIASES.get(name, name)
        args = tokens[1:]
        handlers = {
            "start": self._cmd_start,
            "status": lambda a: self.display.render_status(self.system),
            "orders": lambda a: self.display.render_orders(self.system.order_manager.orders),
            "riders": lambda a: self.display.render_rider_logs(self.system.riders),
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": lambda a: HELP_TEXT,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }
        handler = handlers.get(name)
        if handler is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
        return handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: Sequence[str]) -> str:
        """Create an order and assign it to the best rider."""
        if args:
            text = " ".join(args)
        else:
            text = self._reader("Enter restaurant_x restaurant_y customer_x customer_y: ")
        tokens = [t for t in re.split(r"[\s,\[\]]+", text) if t]
        try:
            res_x, res_y, cus_x, cus_y = self.parse_coordinates(tokens)
        except ValueError as exc:
            return f"Invalid input: {exc}."

        order_manager = self.system.order_manager
        try:
            order = order_manager.create_order((res_x, res_y), (cus_x, cus_y))
        except ValueError as exc:
            return f"Invalid order: {exc}."

        self.system.add_funds(int(self.system.get_config("order_fee", 100)))
        new_rider = self.system.recruit_rider_if_eligible()
        rider = order_manager.assign_order(order)
        if rider is None:
            return (f"Order #{order.id} created and queued: no rider is available yet "
                    f"(funds {self.system.funds}).")

        speed = rider.speed
        leg1 = self.planner.plan(rider.position, order.restaurant_pos, speed)
        leg2 = self.planner.plan(order.restaurant_pos, order.customer_pos, speed)
        polyline = [rider.position] + list(leg1.waypoints) + list(leg2.waypoints)
        total_ticks = leg1.estimated_ticks + leg2.estimated_ticks
        total_distance = leg1.total_distance + leg2.total_distance
        map_text = self.display.render_map(riders=[rider], orders=[order], routes=[polyline])
        return self.display.render_start_result(
            order, rider, new_rider, speed, total_ticks, total_distance, map_text)

    def _cmd_map(self, args: Sequence[str]) -> str:
        """Render the map with riders and active orders."""
        return self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders)

    def _cmd_tick(self, args: Sequence[str]) -> str:
        """Advance the simulation clock."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                return "Tick count must be an integer."
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            return f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}."
        lines: List[str] = []
        for _ in range(count):
            completed = self.system.tick_once()
            for order in completed:
                lines.append(
                    f"Tick {self.system.tick}: order #{order.id} delivered by rider "
                    f"#{order.rider_id} (time taken {order.time_taken} ticks).")
            for order, rider in self.system.last_assignments:
                lines.append(
                    f"Tick {self.system.tick}: order #{order.id} assigned to rider #{rider.rider_id}.")
        lines.append(
            f"Simulation now at tick {self.system.tick}. Funds: {self.system.funds}. "
            f"Active orders: {len(self.system.order_manager.active_orders)}.")
        return "\n".join(lines)

    def _cmd_history(self, args: Sequence[str]) -> str:
        """List previously entered commands."""
        if not self.command_history:
            return "History is empty."
        return "\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self.command_history, 1))

    def _cmd_quit(self, args: Sequence[str]) -> str:
        """Stop the main loop."""
        self.system.stop()
        return "Exiting dispatch simulator."
