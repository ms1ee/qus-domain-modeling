"""Command-line interface: parsing, validation, history and command dispatch."""

from __future__ import annotations

import logging
import math
from typing import Callable, Sequence

try:  # Enables line editing and up/down history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

from display import DisplayManager
from order_model import COMPLETED, COORD_INPUT_MAX
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "check",
    "h": "history",
    "?": "help",
    "q": "quit",
    "x": "exit",
    "exit": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x/y, customer x/y, 0-1000).
                       Prompts for the coordinates if omitted.
  status (st)          Show system funds, riders, their state and orders.
  orders (o)           Show details for all orders.
  riders (r)           Show every recorded rider status change.
  map (m)              Show the ASCII map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  check (c)            Run system state consistency checks.
  history (h)          Show command history.
  !!                   Repeat the previous command.
  help (?)             Show this help.
  quit / exit (q, x)   Leave the simulator.
"""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system: The SystemManager being controlled.
        display: Renderer for status and maps.
        command_history: Every command line entered, in order.
    """

    def __init__(self, system: SystemManager, display: DisplayManager,
                 reader: Callable[[str], str] = input,
                 writer: Callable[[str], None] = print) -> None:
        self.system = system
        self.display = display
        self.command_history: list[str] = []
        self._reader = reader
        self._writer = writer
        self._planner = PathPlanner()
        self._commands: dict[str, Callable[[list[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def write(self, text: str) -> None:
        """Write a line of output."""
        self._writer(text)

    # ------------------------------------------------------------------ #
    # Parsing and validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_line(line: str) -> tuple[str, list[str]]:
        """Split a command line into a normalised command name and arguments."""
        tokens = line.strip().split()
        if not tokens:
            return "", []
        command = tokens[0].lower()
        return ALIASES.get(command, command), tokens[1:]

    @staticmethod
    def validate_coordinates(values: Sequence[str]) -> list[int]:
        """Validate four integer coordinates in the range 0-1000.

        Raises:
            ValueError: With a descriptive message on invalid input.
        """
        if len(values) != 4:
            raise ValueError("Expected 4 integer coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        coords: list[int] = []
        for token in values:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= COORD_INPUT_MAX:
                raise ValueError(f"Coordinate {value} is out of range 0-{COORD_INPUT_MAX}")
            coords.append(value)
        return coords

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Read and execute commands until the system stops running."""
        self.write("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._reader("> ")
            except (EOFError, KeyboardInterrupt):
                self.write("")
                break
            if not line.strip():
                continue
            if line.strip() == "!!":
                if not self.command_history:
                    self.write("No previous command.")
                    continue
                line = self.command_history[-1]
            self.command_history.append(line.strip())
            self.execute(line)

    def execute(self, line: str) -> None:
        """Execute one command line, reporting errors without stopping."""
        command, args = self.parse_line(line)
        handler = self._commands.get(command)
        if handler is None:
            self.write(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self.write(f"Input error: {exc}")
        except Exception:  # noqa: BLE001 - keep the simulator alive
            logger.exception("Command '%s' failed", command)
            self.write("Unexpected error while executing the command. "
                       "The system state was preserved; see the log for details.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _prompt(self, label: str) -> str:
        return self._reader(f"{label}: ")

    def cmd_start(self, args: list[str]) -> None:
        """Place an order and show the assignment and planned route."""
        if not args:
            args = [self._prompt(label) for label in
                    ("Restaurant x", "Restaurant y", "Customer x", "Customer y")]
        coords = self.validate_coordinates(args)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        order, recruited = self.system.submit_order(restaurant, customer)
        self.write(f"Order #{order.id} placed at tick {self.system.simulated_time}.")
        self.write(f"Restaurant grid point: {order.res_pos}   "
                   f"Customer grid point: {order.cus_pos}")
        if recruited:
            ids = ", ".join(f"#{r.rider_id}" for r in recruited)
            self.write(f"New rider added: {ids} (funds now {self.system.funds})")
        else:
            self.write("No new rider added.")

        rider = self.system.get_rider(order.rider_id) if order.rider_id is not None else None
        if rider is None:
            self.write("No rider available yet; the order stays pending until funds allow recruitment.")
            return

        route = self._planner.plan_multi(rider.location, [order.res_pos, order.cus_pos])
        points = [rider.location] + route.waypoints
        distance = PathPlanner.path_length(points)
        speed = rider.speed if rider.speed > 0 else 1
        eta = math.ceil(distance / speed)
        self.write(f"Assigned rider: #{rider.rider_id} (status: {rider.state_name}, "
                   f"active orders: {len(rider.active_orders())})")
        self.write(f"Speed: {rider.speed} units/tick | Route length: {distance} units | "
                   f"Estimated time: {eta} ticks")
        self.write("Route map:")
        self.write(self.display.render_map(route_points=points))

    def cmd_status(self, args: list[str]) -> None:
        """Show system funds, riders and their orders."""
        self.write(self.display.render_status())

    def cmd_orders(self, args: list[str]) -> None:
        """Show details for all orders."""
        self.write(self.display.render_orders())

    def cmd_riders(self, args: list[str]) -> None:
        """Show every recorded rider status change."""
        self.write(self.display.render_rider_log())

    def cmd_map(self, args: list[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.write(self.display.render_map())

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("Tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        completed = len([o for o in self.system.orders if o.status == COMPLETED])
        self.write(f"Simulated time is now tick {self.system.simulated_time} | "
                   f"completed orders: {completed}")

    def cmd_check(self, args: list[str]) -> None:
        """Run system state consistency checks."""
        issues = self.system.check_consistency()
        if not issues:
            self.write("System state is consistent.")
        else:
            self.write("Consistency issues found:")
            for issue in issues:
                self.write(f"  - {issue}")

    def cmd_history(self, args: list[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self.write("No commands entered yet.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self.write(f"{index:>4}  {line}")

    def cmd_help(self, args: list[str]) -> None:
        """Show the command reference."""
        self.write(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the simulator."""
        self.system.is_running = False
        self.write("Goodbye.")
