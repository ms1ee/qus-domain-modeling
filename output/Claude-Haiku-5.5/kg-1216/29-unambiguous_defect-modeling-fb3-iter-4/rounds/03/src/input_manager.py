"""Command parsing, validation and the interactive dispatch loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows
    readline = None

from config import MAP_SIZE
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 10000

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
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Prompts if omitted.
  status               Funds, riders, their state and assigned orders.
  orders               Details of all orders (time, locations, distance, rider).
  riders               Every recorded rider status change.
  map                  Show the ASCII map with riders and pending orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [path]          Save configuration, riders and orders as JSON.
  history              Show command history.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick w=save h=help q=quit
           !! repeats the previous command. Use arrow keys for history when available."""


class InputManager:
    """Parses user commands and routes them to handlers.

    Attributes:
        commandHistory: Every command line entered, in order.
    """

    def __init__(self, system, display, input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[[str], None]] = None) -> None:
        """Create the command interpreter.

        Args:
            system: The :class:`system.SystemManager` to operate on.
            display: The :class:`display.DisplayManager` used for output.
            input_func: Replacement for :func:`input` (useful for tests).
            output_func: Replacement for :func:`print`.
        """
        self.system = system
        self.display = display
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.commandHistory: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def out(self, text: str = "") -> None:
        """Write a line to the output channel."""
        self.output_func(text)

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Four string tokens.

        Returns:
            The four integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"{value} is outside the allowed range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.system.is_running = False
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped == "!!":
                if not self.commandHistory:
                    self.out("No previous command.")
                    continue
                stripped = self.commandHistory[-1]
                self.out(f"Repeating: {stripped}")
            self.commandHistory.append(stripped)
            try:
                self.handle_command(stripped)
            except Exception:  # Graceful recovery from unexpected errors.
                logger.exception("Command failed: %s", stripped)
                self.out("An unexpected error occurred; checking system state.")
                for issue in self.system.check_consistency():
                    self.out(f"  repaired: {issue}")

    def handle_command(self, line: str) -> None:
        """Parse one command line and execute it."""
        parts = line.strip().split()
        if not parts:
            return
        name = parts[0].lower()
        command = ALIASES.get(name, name)
        handler = self._handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        handler(parts[1:])

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order from four coordinates."""
        if args:
            tokens = args
        else:
            raw = self.input_func("Enter restaurant_x restaurant_y customer_x customer_y: ")
            tokens = raw.replace(",", " ").split()
        tokens = [t for t in (x.strip() for x in " ".join(tokens).replace(",", " ").split(" ")) if t]
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self.out(f"Invalid input: {exc}")
            return
        try:
            result = self.system.dispatch_order((rx, ry), (cx, cy))
        except ValueError as exc:
            self.out(f"Invalid order: {exc}")
            return
        except RuntimeError as exc:
            self.out(f"Cannot accept order: {exc}")
            return
        self._print_order_result(result, (rx, ry), (cx, cy))

    def _print_order_result(self, result, raw_res, raw_cus) -> None:
        """Print the summary and route map for a newly accepted order."""
        order = result["order"]
        rider = result["rider"]
        rx, ry = order.restaurant_pos
        cx, cy = order.customer_pos
        self.out(f"Order #{order.id} accepted.")
        self.out(f"  Restaurant: input {raw_res} -> stop ({rx}, {ry}), "
                 f"grid cell {PathPlanner.grid_cell(rx, ry)}")
        self.out(f"  Customer  : input {raw_cus} -> stop ({cx}, {cy}), "
                 f"grid cell {PathPlanner.grid_cell(cx, cy)}")
        if result["new_rider"]:
            self.out(f"  New rider recruited: #{rider.rider_id} "
                     f"(cost {self.system.rider_recruitment_cost}, "
                     f"funds now {self.system.funds})")
        else:
            self.out("  No new rider recruited.")
        self.out(f"  Assigned rider: #{rider.rider_id} | speed {rider.speed} units/tick | "
                 f"route {result['route_length']} units | ETA ~{result['eta_ticks']} ticks")
        self.out("  Route map:")
        self.out(self.display.render_map(route=result["route"]))
        self.out(self.display.render_legend())

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        self.out(self.display.render_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Show the order table."""
        self.out(self.display.render_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider status change record."""
        self.out(self.display.render_rider_records())

    def cmd_map(self, args: List[str]) -> None:
        """Show the current map."""
        self.out(self.display.render_map())
        self.out(self.display.render_legend())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.out(f"'{args[0]}' is not an integer tick count.")
                return
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                self.out(f"Tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
                return
        before = len(self.system.completed_orders)
        for _ in range(count):
            self.system.step()
        issues = self.system.check_consistency()
        delivered = len(self.system.completed_orders) - before
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
                 f"Orders delivered: {delivered}.")
        for issue in issues:
            self.out(f"  repaired: {issue}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to JSON."""
        path = args[0] if args else None
        try:
            written = self.system.export_state(path)
        except OSError as exc:
            self.out(f"Could not save state: {exc}")
            return
        self.out(f"State saved to {written}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.commandHistory:
            self.out("No commands entered yet.")
            return
        for index, entry in enumerate(self.commandHistory, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False
        self.out("Goodbye.")
