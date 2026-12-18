"""Command parsing, validation, history and the interactive loop."""

import logging
import math
from typing import Callable, List, Optional, Sequence, Tuple

from display import DisplayManager
from order_model import validate_coordinates
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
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
}

COMMANDS = {
    "start",
    "status",
    "orders",
    "riders",
    "map",
    "tick",
    "save",
    "history",
    "help",
    "quit",
    "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y; 0-1000)
  status               Show funds and every rider's state
  orders               Show all orders with timing details
  riders               Show every rider status change record
  map                  Show the ASCII map with riders and active orders
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save system state to JSON (default state.json)
  history              Show command history
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s, st, o, r, m, t, w, h, q, e; '!!' repeats the last command."""


class InputManager:
    """Parses user commands and dispatches them to the system.

    Attributes:
        command_history: Every accepted command line, oldest first.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        reader: Callable[[str], str] = input,
    ) -> None:
        """Create the input handler.

        Args:
            system: The system manager that executes commands.
            display: Renderer for output.
            reader: Function used to read a line of input.
        """
        self.system = system
        self.display = display
        self.reader = reader
        self.command_history: List[str] = []
        self.planner = PathPlanner()

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------
    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)``.

        Raises:
            ValueError: If the command is unknown.
        """
        tokens = line.strip().split()
        if not tokens:
            raise ValueError("Empty command")
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        if name not in COMMANDS:
            raise ValueError(f"Unknown command '{tokens[0]}'. Type 'help' for a list.")
        return name, tokens[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Four strings representing integers.

        Returns:
            List of four integers in range 0..1000.

        Raises:
            ValueError: If the tokens are invalid.
        """
        return validate_coordinates(list(tokens))

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it, and print the route summary."""
        if not args:
            prompt = "Enter restaurant x, restaurant y, customer x, customer y: "
            args = self.reader(prompt).replace(",", " ").split()
        coords = self.parse_coordinates(args)
        order = self.system.orders.create_order(*coords)
        assigned, new_rider = self.system.dispatch_order(order)

        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        print(f"Order #{order.id} created.")
        print(f"Restaurant grid point: ({rx}, {ry})")
        print(f"Customer grid point:   ({cx}, {cy})")
        if new_rider is not None:
            print(f"New rider added: yes (Rider #{new_rider.rider_id})")
        else:
            print("New rider added: no")

        if assigned is None:
            print(
                f"No rider available; order #{order.id} is pending "
                f"(funds: {self.system.funds})."
            )
            return

        speed = assigned.speed
        first = self.planner.plan(assigned.position, order.res_pos)
        second = self.planner.plan(order.res_pos, order.cus_pos)
        points = list(first.points) + list(second.points[1:])
        total = first.total_distance + second.total_distance
        ticks = math.ceil(total / speed) if total else 0
        print(f"Assigned to: Rider #{assigned.rider_id} (speed {speed} units/tick)")
        print(f"Route distance: {total} units; estimated time: {ticks} ticks")
        print(self.display.render_map(points))

    def _cmd_status(self, _args: List[str]) -> None:
        """Print the status snapshot."""
        print(self.display.render_status())

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print the order table."""
        print(self.display.render_orders())

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print the rider status-change history."""
        print(self.display.render_rider_history())

    def _cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
            if count < 1 or count > 10000:
                raise ValueError("Tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")
        for rider in self.system.riders:
            print(
                f"  Rider #{rider.rider_id} at ({rider.x}, {rider.y}) "
                f"{STATE_NAMES.get(rider.state, 'unknown')}"
            )

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system snapshot to JSON."""
        path = args[0] if args else "state.json"
        self.system.save_state(path)
        print(f"State saved to {path}")

    def _cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            print(f"  {index:>3}: {entry}")

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------
    def handle(self, line: str) -> bool:
        """Process one input line.

        Args:
            line: Raw user input.

        Returns:
            True if the program should keep running.
        """
        stripped = line.strip()
        if not stripped:
            return self.system.is_running
        if stripped == "!!":
            if not self.command_history:
                raise ValueError("No previous command to repeat")
            stripped = self.command_history[-1]
            print(f"Repeating: {stripped}")
        self.command_history.append(stripped)

        command, args = self.parse_command(stripped)
        handlers = {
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
        handlers[command](args)
        return self.system.is_running

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.reader("dispatch> ")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            try:
                self.handle(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unexpected error handling command")
                print(f"Unexpected error: {exc}. The system state was preserved.")
