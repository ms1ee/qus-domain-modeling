"""Command parsing, input validation and command dispatch for the CLI."""

import json
import logging
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

PROMPT = "dispatch> "

SHORTCUTS: Dict[str, str] = {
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
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] (s)  Create an order: restaurant then customer coordinates (0-1000)
  status (st)              Show system funds, riders, states and order lists
  orders (o)               Show details of all orders
  riders (r)               Show every recorded rider status change
  map (m)                  Show the ASCII city map
  tick [n] (t)             Advance the simulation by n ticks (default 1)
  save [file] (w)          Save a JSON snapshot (default dispatch_snapshot.json)
  history                  Show command history ('!!' repeats the last command)
  help (h, ?)              Show this help
  quit (q) / exit (x)      Exit the program"""


class InputManager:
    """Parses and validates user commands and dispatches them."""

    min_coordinate = 0
    max_coordinate = 1000

    def __init__(self, system: SystemManager, order_manager: OrderManager,
                 display: Optional[DisplayManager] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager instance.
            order_manager: The OrderManager instance.
            display: Optional DisplayManager (created if omitted).
            input_func: Function used to read input (default: builtin input).
            output_func: Function used to write output (default: print).
        """
        self.system = system
        self.orders = order_manager
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history: List[str] = []
        self._input = input_func or input
        self._output = output_func or print
        self._commands: Dict[str, Callable[[Sequence[str]], None]] = {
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

    def _print(self, text: str = "") -> None:
        """Write a line to the output."""
        self._output(text)

    # ------------------------------------------------------------ main loop
    def run(self) -> None:
        """Run the interactive command loop until quit/exit."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = self._input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            line = raw.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("No previous command.")
                    continue
                line = self.command_history[-1]
                self._print(f"Repeating: {line}")
            self.command_history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Command failed: %s", line)
                self._print(f"Error: unexpected failure ({exc}). Continuing.")
                self.system.check_consistency()

    def execute(self, line: str) -> None:
        """Parse and run a single command line.

        Args:
            line: Raw command text.
        """
        tokens = line.split()
        if not tokens:
            return
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        handler(tokens[1:])

    # ------------------------------------------------------------ validation
    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates.

        Args:
            tokens: Four string tokens: restaurant_x restaurant_y customer_x customer_y.

        Returns:
            The four integer values.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not self.min_coordinate <= value <= self.max_coordinate:
                raise ValueError(f"coordinate {value} is out of range "
                                 f"{self.min_coordinate}-{self.max_coordinate}")
            values.append(value)
        return values

    # -------------------------------------------------------------- commands
    def _cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, recruit if needed, assign it and show the route."""
        if not args:
            self._print("Enter: restaurant_x restaurant_y customer_x customer_y")
            args = self._input("start> ").split()
        try:
            coords = self.parse_coordinates(args)
        except ValueError as exc:
            self._print(f"Input error: {exc}")
            return

        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        tick = self.system.current_tick
        order = self.orders.create_order(res_pos, cus_pos, tick)
        recruited = self.system.try_recruit(len(self.orders.pending))
        rider = self.orders.assign_order(order)

        self._print(f"Order #{order.id} created at tick {tick}.")
        self._print(f"  Restaurant grid point: {order.res_pos}")
        self._print(f"  Customer grid point:   {order.cus_pos}")
        self._print(f"  Distance: {order.distance:.0f} units")
        if recruited is not None:
            self._print(f"  New rider added: yes (Rider #{recruited.rider_id}, "
                        f"funds now {self.system.funds})")
        else:
            self._print("  New rider added: no")

        if rider is None:
            self._print(f"  No rider available; order stays pending "
                        f"(funds: {self.system.funds}).")
            return

        route = self.planner.plan_route((rider.x, rider.y),
                                        [order.res_pos, order.cus_pos],
                                        rider.speed)
        self._print(f"  Assigned to Rider #{rider.rider_id} at ({rider.x}, {rider.y}), "
                    f"speed {rider.speed} units/tick")
        self._print(f"  Route: {route.total_distance} units, "
                    f"estimated {route.estimated_ticks} tick(s)")
        self._print(self.display.render_map(self.system.riders,
                                            self.orders.active_orders(), route))

    def _cmd_status(self, args: Sequence[str]) -> None:
        """Show the system snapshot."""
        self._print(self.display.render_status(self.system.funds,
                                               self.system.riders,
                                               self.system.current_tick))

    def _cmd_orders(self, args: Sequence[str]) -> None:
        """Show all order details."""
        self._print(self.display.render_orders(self.orders.orders))

    def _cmd_riders(self, args: Sequence[str]) -> None:
        """Show every rider status change record."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: Sequence[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self._print(self.display.render_map(self.system.riders,
                                            self.orders.active_orders()))

    def _cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation clock."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                self._print("Input error: tick count must be an integer")
                return
            if not 1 <= steps <= 1000:
                self._print("Input error: tick count must be between 1 and 1000")
                return
        assigned_total = 0
        for _ in range(steps):
            self.system.tick()
            assigned_total += len(self.orders.dispatch_pending(self.system))
        self._print(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}. "
                    f"Funds: {self.system.funds}. Pending orders: {len(self.orders.pending)}.")
        if assigned_total:
            self._print(f"  Orders newly assigned: {assigned_total}")

    def _cmd_save(self, args: Sequence[str]) -> None:
        """Save a JSON snapshot of the system and orders."""
        path = args[0] if args else "dispatch_snapshot.json"
        data = self.system.to_dict()
        data["orders"] = [o.to_dict() for o in self.orders.orders]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError as exc:
            self._print(f"Error: could not save snapshot ({exc})")
            return
        self._print(f"Snapshot saved to {path}")

    def _cmd_history(self, args: Sequence[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self._print("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"  {index:>3}  {command}")

    def _cmd_help(self, args: Sequence[str]) -> None:
        """Show the help text."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: Sequence[str]) -> None:
        """Exit the program."""
        self.system.shutdown()
        self._print("Goodbye.")
