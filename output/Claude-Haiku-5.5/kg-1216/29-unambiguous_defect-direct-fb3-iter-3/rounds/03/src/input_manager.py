"""Command parsing, validation and the interactive command loop."""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

import grid
from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from grid import MAX_COORD, MIN_COORD

logger = logging.getLogger(__name__)

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for commands. Each command line advances the simulation by one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-800)
  status  (s)          System funds, riders, states and order lists
  orders  (o)          All orders with start time, distance, time taken, rider
  riders  (r)          Status-change log of every rider
  map     (m)          ASCII map of riders, restaurants, customers and streets
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [path] (v)      Save a JSON snapshot (default simulation_state.json)
  history (y)          Show recent commands
  help    (h, ?)       Show this help
  quit / exit (q)      Leave the simulator
  !!                   Repeat the previous command
"""

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "y": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
}

MAX_HISTORY = 100


class InputManager:
    """Parses user commands, validates input and dispatches them.

    Commands are executed through a dispatch table. Errors are reported to the
    user and the loop continues, so the simulation can recover from bad input.
    """

    def __init__(
        self,
        system: Any,
        orders: OrderManager,
        display: DisplayManager,
        reader: Optional[Callable[[str], str]] = None,
        writer: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager instance.
            orders: The OrderManager instance.
            display: The DisplayManager instance.
            reader: Function used to read a line (defaults to ``input``).
            writer: Function used to print output (defaults to ``print``).
        """
        self.system = system
        self.orders = orders
        self.display = display
        self.planner = PathPlanner()
        self.reader: Callable[[str], str] = reader or input
        self.writer: Callable[[str], None] = writer or print
        self.history: list[str] = []
        self._commands: dict[str, Callable[[list[str]], Optional[bool]]] = {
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
    # Parsing and validation
    # ------------------------------------------------------------------
    def parse_command(self, line: str) -> tuple[str, list[str]]:
        """Split a raw input line into a command name and arguments.

        ``!!`` expands to the previous command. Shortcut letters are mapped
        to their full command names.

        Raises:
            ValueError: If ``!!`` is used with an empty history.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat")
            stripped = self.history[-1]
        if not stripped:
            return "", []
        parts = stripped.split()
        name = parts[0].lower()
        name = SHORTCUTS.get(name, name)
        return name, parts[1:]

    def parse_coordinates(self, tokens: list[str]) -> list[int]:
        """Validate four integer coordinates given as tokens.

        Commas and spaces may both separate the values.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``

        Raises:
            ValueError: If the count is wrong, a value is not an integer, or a
                value is outside 0-800.
        """
        values = " ".join(tokens).replace(",", " ").split()
        if len(values) != 4:
            raise ValueError(
                f"Expected 4 integers (restaurant x y, customer x y), got {len(values)}"
            )
        result: list[int] = []
        for text in values:
            try:
                number = int(text)
            except ValueError as exc:
                raise ValueError(f"'{text}' is not an integer") from exc
            if number < MIN_COORD or number > MAX_COORD:
                raise ValueError(
                    f"Coordinate {number} out of range ({MIN_COORD}-{MAX_COORD})"
                )
            result.append(number)
        return result

    # ------------------------------------------------------------------
    # Loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the user quits.

        Each iteration reads one command, executes it, and then advances the
        simulation by one tick while the system is still running.
        """
        self.writer(WELCOME)
        while self.system.is_running():
            try:
                line = self.reader("> ")
            except (EOFError, KeyboardInterrupt):
                self.writer("\nExiting.")
                self.system.stop()
                break
            keep_going = self.execute(line)
            if not keep_going:
                break
            if self.system.is_running():
                self.system.tick()

    def execute(self, line: str) -> bool:
        """Execute one command line.

        Returns:
            False if the command requested exit, otherwise True.
        """
        try:
            name, args = self.parse_command(line)
        except ValueError as exc:
            self.writer(f"Input error: {exc}")
            return True
        if not name:
            return True
        if line.strip() != "!!":
            self.history.append(line.strip())
            if len(self.history) > MAX_HISTORY:
                del self.history[: len(self.history) - MAX_HISTORY]

        handler = self._commands.get(name)
        if handler is None:
            self.writer(f"Unknown command '{name}'. Type 'help' for a list of commands.")
            return True
        try:
            result = handler(args)
        except ValueError as exc:
            self.writer(f"Input error: {exc}")
            return True
        except OSError as exc:
            self.writer(f"File error: {exc}")
            return True
        except Exception as exc:  # noqa: BLE001 - keep the simulator alive
            logger.exception("Unexpected error while running '%s'", name)
            self.writer(f"Unexpected error: {exc}. The system state was preserved.")
            return True
        return result is not False

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: list[str]) -> None:
        """Create an order, assign a rider and show the route."""
        if not args:
            args = self.reader(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        rx, ry, cx, cy = self.parse_coordinates(args)
        order = self.orders.create_order(rx, ry, cx, cy)
        rider, recruited = self.orders.dispatch(order)

        restaurant = order.res_pos
        customer = order.cus_pos
        self.writer(f"Order #{order.id} created.")
        self.writer(
            f"  Restaurant: input ({rx}, {ry}) -> grid {restaurant} "
            f"cell {self.display.cell_label(*restaurant)}"
        )
        self.writer(
            f"  Customer:   input ({cx}, {cy}) -> grid {customer} "
            f"cell {self.display.cell_label(*customer)}"
        )
        if recruited:
            self.writer(
                f"  New rider added: yes (rider #{rider.rider_id}); "
                f"system funds now {self.system.funds}"
            )
        else:
            self.writer("  New rider added: no")
        self.writer(
            f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick"
        )
        route = self.planner.plan_multi(rider.position, [restaurant, customer])
        self.writer(self.display.render_route(rider.position, route, rider.speed))
        return None

    def _cmd_status(self, args: list[str]) -> None:
        """Show the system status snapshot."""
        self.writer(self.display.render_status())

    def _cmd_orders(self, args: list[str]) -> None:
        """Show all orders."""
        self.writer(self.display.render_orders())

    def _cmd_riders(self, args: list[str]) -> None:
        """Show every rider's status-change log."""
        self.writer(self.display.render_riders())

    def _cmd_map(self, args: list[str]) -> None:
        """Show the ASCII map."""
        self.writer(self.display.render_map())

    def _cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from exc
            if not 1 <= count <= 1000:
                raise ValueError("Tick count must be between 1 and 1000")
        final = self.system.run_ticks(count)
        self.writer(f"Advanced {count} tick(s). Current tick: {final}")

    def _cmd_save(self, args: list[str]) -> None:
        """Save the system snapshot to a JSON file."""
        path = args[0] if args else "simulation_state.json"
        self.system.save_state(path)
        self.writer(f"System state saved to {path}")

    def _cmd_history(self, args: list[str]) -> None:
        """Print recent commands."""
        if not self.history:
            self.writer("No commands in history.")
            return
        for index, entry in enumerate(self.history[-20:], start=max(1, len(self.history) - 19)):
            self.writer(f"  {index:>3}  {entry}")

    def _cmd_help(self, args: list[str]) -> None:
        """Show the command help text."""
        self.writer(HELP_TEXT)

    def _cmd_quit(self, args: list[str]) -> bool:
        """Stop the simulation and leave the loop."""
        self.system.stop()
        self.writer("Goodbye.")
        return False
