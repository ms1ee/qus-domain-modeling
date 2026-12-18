"""Command parsing, input validation and the interactive loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

import persistence
from config import param
from display import DisplayManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

PROMPT = "dispatch> "
BANNER = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for commands. Shortcuts: s=start st=status o=orders "
    "r=riders m=map t=tick w=save h=help q=quit !!=repeat last"
)
HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-1000)
  status               Funds, riders and their active orders
  orders               All orders with timing and assignment
  riders               Status-change history of every rider
  map                  ASCII map of riders and active orders
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save a JSON snapshot (default dispatch_snapshot.json)
  history              Show recent commands
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s, st, o, r, m, t, w, h, ?, q, x, hist, !! (repeat last)"""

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
    "x": "exit",
    "hist": "history",
}


class CommandError(Exception):
    """A user-facing error in a command or its arguments."""


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Validate four integer coordinates.

    Args:
        tokens: Textual coordinate tokens.

    Returns:
        The four coordinates as integers.

    Raises:
        CommandError: If the count, type or range is invalid.
    """
    if len(tokens) != 4:
        raise CommandError(
            "expected 4 coordinates: restaurant_x restaurant_y "
            "customer_x customer_y"
        )
    max_value = int(param("coord_max_input"))
    values = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise CommandError(f"'{token}' is not an integer") from None
        if not 0 <= value <= max_value:
            raise CommandError(
                f"coordinate {value} is out of range 0-{max_value}"
            )
        values.append(value)
    return values


class InputManager:
    """Reads commands, validates them and dispatches to handlers.

    Attributes:
        system: The ``SystemManager`` being driven.
        display: The ``DisplayManager`` used for output.
        command_history: Previously entered commands (bounded).
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: The system to control.
            display: The display helper.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print output.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._print = output_func
        self._max_history = int(param("history_size"))
        self._planner = PathPlanner()
        self._handlers: Dict[str, Callable[[Sequence[str]], None]] = {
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

    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        self._print(BANNER)
        while self.system.running_state:
            try:
                line = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self._print(f"Repeating: {line}")
            self._remember(line)
            try:
                self.execute(line)
            except CommandError as exc:
                self._print(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected error while running command")
                self._print(
                    "Unexpected internal error; system state preserved. "
                    "Details were logged."
                )
        self._print("Goodbye.")

    def _remember(self, line: str) -> None:
        """Append a command to the bounded history."""
        self.command_history.append(line)
        overflow = len(self.command_history) - self._max_history
        if overflow > 0:
            del self.command_history[:overflow]

    def execute(self, line: str) -> None:
        """Parse and run one command line.

        Args:
            line: The raw command text.

        Raises:
            CommandError: If the command is unknown or its arguments are bad.
        """
        parts = line.split()
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            raise CommandError(f"unknown command '{parts[0]}'. Type 'help'.")
        handler(parts[1:])

    def _cmd_start(self, args: Sequence[str]) -> None:
        """Handle ``start``: place an order and show its route."""
        tokens = list(args)
        if not tokens:
            tokens = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = parse_coordinates(tokens)
        result = self.system.submit_order(coords)
        order = result["order"]
        rider = result["rider"]
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        self._print(f"Order {order.id} created.")
        self._print(f"Restaurant grid point: ({rx}, {ry})")
        self._print(f"Customer grid point: ({cx}, {cy})")
        if result["new_rider"]:
            self._print(
                f"New rider added: yes (rider {self.system.rider_id_counter})"
            )
        else:
            self._print("New rider added: no")
        if rider is None:
            self._print(
                "No rider is available; the order is queued until a rider "
                "can be recruited."
            )
            return
        route = self._planner.plan_route(
            (rider.x, rider.y), [order.res_pos, order.cus_pos], rider.speed
        )
        self._print(
            f"Assigned to rider {rider.rider_id} | speed: {rider.speed} "
            f"units/tick | estimated time: {route.total_time} tick(s)"
        )
        self._print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.pending_orders,
                route,
            )
        )

    def _cmd_status(self, args: Sequence[str]) -> None:
        """Handle ``status``."""
        self._print(self.display.format_status(self.system))

    def _cmd_orders(self, args: Sequence[str]) -> None:
        """Handle ``orders``."""
        self._print(self.display.format_orders(self.system.order_manager))

    def _cmd_riders(self, args: Sequence[str]) -> None:
        """Handle ``riders``."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args: Sequence[str]) -> None:
        """Handle ``map``."""
        self._print(
            self.display.render_map(
                self.system.riders, self.system.order_manager.pending_orders
            )
        )

    def _cmd_tick(self, args: Sequence[str]) -> None:
        """Handle ``tick [n]``: advance simulated time."""
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError("tick count must be an integer") from None
        else:
            count = 1
        if not 1 <= count <= 10000:
            raise CommandError("tick count must be between 1 and 10000")
        before = len(self.system.order_manager.completed_orders)
        for _ in range(count):
            self.system.tick()
        delivered = len(self.system.order_manager.completed_orders) - before
        self._print(
            f"Advanced {count} tick(s); clock is now "
            f"{self.system.tick_count}. Orders delivered: {delivered}."
        )

    def _cmd_save(self, args: Sequence[str]) -> None:
        """Handle ``save [path]``."""
        path = args[0] if args else "dispatch_snapshot.json"
        try:
            persistence.save_snapshot(self.system, path)
        except OSError as exc:
            raise CommandError(f"could not write '{path}': {exc}") from None
        self._print(f"Snapshot saved to {path}.")

    def _cmd_history(self, args: Sequence[str]) -> None:
        """Handle ``history``."""
        recent = self.command_history[-20:]
        if not recent:
            self._print("No commands yet.")
            return
        for index, command in enumerate(recent, start=1):
            self._print(f"  {index:>2}. {command}")

    def _cmd_help(self, args: Sequence[str]) -> None:
        """Handle ``help``."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: Sequence[str]) -> None:
        """Handle ``quit`` and ``exit``."""
        self.system.shutdown()
