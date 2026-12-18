"""Command parsing, input validation and command dispatch.

Supported commands (shortcut in brackets):
    start [rx ry cx cy]  [s]  create an order and dispatch it
    status               [st] system funds, riders and their orders
    orders               [o]  details of all orders
    riders               [r]  every rider status change
    map                  [m]  ASCII map with riders and orders
    tick [n]             [t]  advance the simulation by n ticks
    history              [hist] list previously entered commands
    help                 [h, ?] show help
    quit / exit          [q, x] leave the program

History recall: ``!!`` repeats the last command and ``!n`` repeats the n-th
command in the history list.
"""
from __future__ import annotations

import logging
import math
from typing import Callable, Optional

from config import MAX_INPUT_COORD, MAX_TICKS_PER_COMMAND
from order_model import Order
from path_planner import PathPlanner, manhattan_distance
from display import DisplayManager
from system import SystemManager

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES: dict[str, str] = {
    "s": "start", "start": "start",
    "st": "status", "status": "status",
    "o": "orders", "orders": "orders",
    "r": "riders", "riders": "riders",
    "m": "map", "map": "map",
    "t": "tick", "tick": "tick",
    "hist": "history", "history": "history",
    "h": "help", "help": "help", "?": "help",
    "q": "quit", "quit": "quit",
    "x": "exit", "exit": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (s)    Enter restaurant and customer coordinates (0-1000)
  status               (st)   Show funds, riders and their orders
  orders               (o)    Show all order details
  riders               (r)    Show every rider status change
  map                  (m)    Show the ASCII map
  tick [n]             (t)    Advance the simulation by n ticks (default 1)
  history              (hist) Show command history
  help                 (h,?)  Show this help
  quit / exit          (q,x)  Leave the program
History: !! repeats the last command, !n repeats command number n."""


def parse_coordinates(tokens: list[str]) -> list[int]:
    """Validate four user-entered integer coordinates.

    Args:
        tokens: Strings ``[rx, ry, cx, cy]``.

    Returns:
        The four integers.

    Raises:
        ValueError: If the count is wrong, a value is not an integer, or a
            value lies outside 0-1000.
    """
    if len(tokens) != 4:
        raise ValueError("expected four coordinates: restaurant_x restaurant_y customer_x customer_y")
    values: list[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not 0 <= value <= MAX_INPUT_COORD:
            raise ValueError(f"coordinate {value} is out of range 0-{MAX_INPUT_COORD}")
        values.append(value)
    return values


class InputManager:
    """Parses user commands and produces textual responses.

    Attributes:
        system: The SystemManager being controlled.
        display: The DisplayManager used for output formatting.
        command_history: Executed command strings, oldest first.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        input_func: Callable[[str], str] = input,
    ) -> None:
        """Create the command interpreter.

        Args:
            system: The SystemManager to control.
            display: The DisplayManager for output.
            input_func: Function used to read additional prompts (for
                interactive coordinate entry).
        """
        self.system = system
        self.display = display
        self.command_history: list[str] = []
        self._input_func = input_func
        self._planner = PathPlanner()

    def execute(self, line: str) -> str:
        """Execute one command line and return the output text.

        Input errors are reported as messages; unexpected exceptions are
        propagated to the caller so they can be logged and recovered from.

        Args:
            line: Raw text typed by the user.

        Returns:
            The response text (may be empty).
        """
        raw = line.strip()
        if not raw:
            return ""
        if raw.startswith("!"):
            resolved = self._resolve_history(raw)
            if resolved is None:
                return f"Input error: no history entry matches '{raw}'"
            raw = resolved
        tokens = raw.split()
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for the list of commands."
        self.command_history.append(raw)
        args = tokens[1:]
        try:
            if command == "start":
                return self._cmd_start(args)
            if command == "tick":
                return self._cmd_tick(args)
        except ValueError as exc:
            return f"Input error: {exc}"

        handlers: dict[str, Callable[[], str]] = {
            "status": lambda: self.display.format_status(),
            "orders": lambda: self.display.format_orders(),
            "riders": lambda: self.display.format_rider_log(),
            "map": lambda: self._cmd_map(),
            "history": lambda: self._cmd_history(),
            "help": lambda: HELP_TEXT,
            "quit": lambda: self._cmd_quit(),
            "exit": lambda: self._cmd_quit(),
        }
        return handlers[command]()

    def _resolve_history(self, raw: str) -> Optional[str]:
        """Translate a history reference (``!!`` or ``!n``) to a command.

        Args:
            raw: The history reference typed by the user.

        Returns:
            The referenced command string, or None if it does not exist.
        """
        if raw == "!!":
            return self.command_history[-1] if self.command_history else None
        try:
            index = int(raw[1:])
        except ValueError:
            return None
        if 1 <= index <= len(self.command_history):
            return self.command_history[index - 1]
        return None

    def _cmd_start(self, args: list[str]) -> str:
        """Create an order from coordinates, dispatch it and show the route.

        If no coordinates are given they are requested interactively.

        Args:
            args: Coordinate tokens following the command.

        Returns:
            Order confirmation, assignment details and the route map.

        Raises:
            ValueError: On invalid coordinates (reported to the user).
        """
        if not args:
            args = self._input_func("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        values = parse_coordinates(args)
        rx, ry, cx, cy = values

        order_manager = self.system.order_manager
        order = order_manager.create_order((rx, ry), (cx, cy))
        riders_before = len(self.system.riders)
        assignments = self.system.dispatch_pending()
        recruited = len(self.system.riders) - riders_before

        lines = [
            f"Order #{order.id} created.",
            f"Restaurant grid point: {order.restaurant_pos}   "
            f"Customer grid point: {order.customer_pos}",
        ]
        if recruited > 0:
            lines.append(f"New rider added: yes (rider #{self.system.riders[-1].rider_id}, "
                         f"funds now {self.system.funds})")
        else:
            lines.append("New rider added: no")

        rider = next((r for o, r in assignments if o is order), None)
        if rider is None:
            lines.append("No rider available (insufficient funds). Order remains pending.")
            return "\n".join(lines)

        pickup_distance = manhattan_distance(rider.position, order.restaurant_pos)
        pickup_ticks = self._planner.estimate_ticks(pickup_distance, rider.speed)
        delivery_ticks = self._planner.estimate_ticks(order.distance, rider.speed)
        lines.append(
            f"Assigned rider #{rider.rider_id}: speed {rider.speed} units/tick, "
            f"state {rider.state_name}, active orders {len(rider.active_orders())}"
        )
        lines.append(
            f"Estimated time: pickup {pickup_ticks} ticks, delivery {delivery_ticks} ticks, "
            f"total {pickup_ticks + delivery_ticks} ticks"
        )
        route = self._planner.plan_route([rider.position, order.restaurant_pos, order.customer_pos])
        lines.append("Route map:")
        lines.append(self.display.render_map(riders=[rider], orders=[order], route=route))
        return "\n".join(lines)

    def _cmd_tick(self, args: list[str]) -> str:
        """Advance the simulation and report the events that occurred.

        Args:
            args: Optional tick count.

        Returns:
            Summary of the new events.

        Raises:
            ValueError: If the count is not a positive integer within limits.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")

        snapshot = {rider.rider_id: len(rider.log) for rider in self.system.riders}
        for _ in range(count):
            self.system.tick()

        events: list[tuple[int, str]] = []
        for rider in self.system.riders:
            start = snapshot.get(rider.rider_id, 0)
            for entry in rider.log[start:]:
                events.append((entry["tick"], self.display.format_event(rider, entry)))
        events.sort(key=lambda item: item[0])
        lines = [f"Advanced {count} tick(s); current tick {self.system.current_tick}."]
        lines.extend(text for _, text in events)
        if not events:
            lines.append("No rider status changes.")
        return "\n".join(lines)

    def _cmd_map(self) -> str:
        """Return the ASCII map of the current system state."""
        return "\n".join([self.display.render_map(), LEGEND])

    def _cmd_history(self) -> str:
        """Return the numbered command history."""
        if not self.command_history:
            return "History is empty."
        return "\n".join(f"{index}: {command}"
                         for index, command in enumerate(self.command_history, start=1))

    def _cmd_quit(self) -> str:
        """Stop the main loop and return a farewell message."""
        self.system.is_running = False
        return "Goodbye."
