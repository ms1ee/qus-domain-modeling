"""Command parsing, validation and the interactive command loop.

Commands:
    start [rx ry cx cy]  place an order (prompts for coordinates if omitted)
    status               system funds, tick, and every rider's state
    orders               table of all orders
    riders               status-change log of every rider
    map                  current ASCII map
    tick [n]             advance the simulation by n ticks (default 1)
    history              list previously entered commands
    help                 show command list
    quit / exit          leave the program

Shortcuts: s, st, o, r, m, t, h, ?, q; '!!' repeats the previous command.
"""

import logging
import re
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from grid_map import MAP_SIZE, grid_index, validate_coordinate

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick", "next": "tick",
    "history": "history", "h": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  place an order (restaurant x y, customer x y; 0-800)
  status  (st)         system funds and rider states
  orders  (o)          details of all orders
  riders  (r)          status-change log of all riders
  map     (m)          ASCII map of the 8x8 grid
  tick [n] (t)         advance simulated time by n ticks (default 1)
  history (h)          previously entered commands
  !!                   repeat the previous command
  help    (?)          show this help
  quit    (q), exit    leave the program"""


class InputManager:
    """Parses and dispatches user commands.

    Attributes:
        system: The SystemManager being controlled.
        display: DisplayManager used for output.
        command_history: Every command line entered, in order.
    """

    def __init__(self, system, display: Optional[DisplayManager] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[..., None]] = None) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: Optional DisplayManager; a default one is created if None.
            input_func: Function used to read lines (defaults to ``input``).
            output_func: Function used to print lines (defaults to ``print``).
        """
        self.system = system
        self.display = display if display is not None else DisplayManager()
        self.command_history: List[str] = []
        self._input = input_func if input_func is not None else input
        self._print = output_func if output_func is not None else print
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a lower-case command and arguments."""
        parts = line.strip().split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse exactly four integer coordinates in the range 0-800.

        Args:
            tokens: Tokens separated by spaces and/or commas.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the format or range is invalid.
        """
        raw = [t for t in re.split(r"[,\s]+", " ".join(tokens)) if t]
        names = ["restaurant x", "restaurant y", "customer x", "customer y"]
        if len(raw) != 4:
            raise ValueError(f"expected 4 integers, got {len(raw)}")
        values = []
        for name, token in zip(names, raw):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{name} '{token}' is not an integer")
            values.append(validate_coordinate(number, name))
        return values

    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self._print(f"Food Delivery Dispatch Simulator (map 0-{MAP_SIZE}). "
                    "Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            try:
                self.handle_line(line)
            except Exception as exc:  # graceful recovery from any failure
                logger.exception("command failed: %r", line)
                self._print(f"Error: {exc}. The system state was preserved.")

    def handle_line(self, line: str) -> bool:
        """Process one input line.

        Returns:
            True if the line was handled (or was empty), False otherwise.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                self._print("No previous command to repeat.")
                return False
            stripped = self.command_history[-1]
            self._print(f"Repeating: {stripped}")
        if not stripped:
            return True
        self.command_history.append(stripped)
        command, args = self.parse_command(stripped)
        name = COMMAND_ALIASES.get(command)
        handler = self._handlers.get(name) if name else None
        if handler is None:
            self._print(f"Unknown command '{command}'. Type 'help' for commands.")
            return False
        handler(args)
        return True

    def cmd_start(self, args: List[str]) -> None:
        """Place an order, dispatch it, and show the planned route."""
        tokens = list(args)
        if not tokens:
            self._print("Enter: restaurant_x restaurant_y customer_x customer_y "
                        "(0-800), or leave blank to cancel.")
            line = self._input("start> ").strip()
            if not line:
                self._print("Order cancelled.")
                return
            tokens = line.split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}. Expected 4 integers in 0-{MAP_SIZE}.")
            return

        result = self.system.place_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]
        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"  Restaurant: input ({rx},{ry}) -> grid cell "
                    f"({grid_index(rx)},{grid_index(ry)}) centre {order.restaurant_center}")
        self._print(f"  Customer:   input ({cx},{cy}) -> grid cell "
                    f"({grid_index(cx)},{grid_index(cy)}) centre {order.customer_center}")
        self._print(f"  Order distance: {order.distance} units")
        if new_rider is not None:
            self._print(f"  New rider added: #{new_rider.rider_id}")
        else:
            self._print("  New rider added: no")
        if rider is None:
            self._print("  No rider available; the order is pending assignment.")
            return

        route = self.system.planner.build_route(
            [rider.position, order.restaurant_center, order.customer_center],
            speed=rider.speed)
        self._print(f"  Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick)")
        self._print(f"  Route distance: {route.total_distance} units, "
                    f"estimated time: {route.estimated_time} ticks")
        self._print(self.display.render_map(self.system, route.points))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self._print(self.display.render_status(self.system))
        problems = self.system.check_consistency()
        for problem in problems:
            self._print(f"Warning: {problem}")

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for every order."""
        self._print(self.display.render_orders(self.system.order_manager))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of every rider."""
        self._print(self.display.render_riders(self.system))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._print(self.display.render_map(self.system))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"Invalid tick count '{args[0]}'; expected an integer.")
                return
            if not 1 <= count <= 1000:
                self._print("Tick count must be between 1 and 1000.")
                return
        for _ in range(count):
            completed = self.system.tick()
            for order in completed:
                self._print(f"Tick {self.system.current_tick}: order #{order.id} "
                            f"delivered by rider #{order.rider_id} "
                            f"(time taken {order.time_taken} ticks).")
        self._print(f"Simulated time is now tick {self.system.current_tick}.")
        for problem in self.system.check_consistency():
            self._print(f"Warning: {problem}")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self._print("No commands entered yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help text."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running = False
        self._print("Goodbye.")
