"""Command-line interaction: parsing, validation, command dispatch and history."""

from __future__ import annotations

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import globalvar
from display import DisplayManager
from order_model import GRID_MAX, GRID_MIN, ORDER_COMPLETED
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import SystemManager

logger = logging.getLogger(__name__)

SHORTCUTS: Dict[str, str] = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Shortcut: n
  status               Show funds, riders and their orders.              Shortcut: s
  orders               Show all orders.                                  Shortcut: o
  riders               Show every recorded rider event.                  Shortcut: r
  map                  Show the ASCII map with riders and orders.        Shortcut: m
  tick [n]             Advance the simulation by n ticks (default 1).    Shortcut: t
  history              Show previously entered commands.
  help                 Show this help.                                   Shortcut: h, ?
  quit / exit          Save and leave the program.                       Shortcut: q
  !!                   Repeat the previous command."""


class InputManager:
    """Reads user commands, validates them and drives the simulation."""

    def __init__(self, system: SystemManager, display: Optional[DisplayManager] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[..., None]] = None) -> None:
        """Create the command handler.

        Args:
            system: The SystemManager to operate on.
            display: Display helper (created if omitted).
            input_func: Function used to read a line (defaults to input).
            output_func: Function used to print text (defaults to print).
        """
        self.system = system
        self.display = display or DisplayManager()
        self._read = input_func or input
        self._write = output_func or print
        self.history: List[str] = []
        self._last_command: Optional[str] = None
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }
        self._enable_readline()

    @staticmethod
    def _enable_readline() -> None:
        """Enable arrow-key editing and history when readline is available."""
        try:
            import readline  # noqa: F401  (imported for side effects)
        except ImportError:
            logger.debug("readline not available; command history limited")

    # ------------------------------------------------------------------ #
    # Parsing and validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a raw input line into a command name and arguments.

        Args:
            line: Raw text entered by the user.

        Returns:
            Tuple (command, arguments). Command is "" for blank input.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        cmd = parts[0].lower()
        cmd = SHORTCUTS.get(cmd, cmd)
        return cmd, parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Raw string tokens.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 coordinates (restaurant x y, customer x y), got {len(tokens)}"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if value < GRID_MIN or value > GRID_MAX:
                raise ValueError(
                    f"coordinate {value} is out of range {GRID_MIN}-{GRID_MAX}"
                )
            values.append(value)
        return values

    def _read_coordinates(self, args: Sequence[str]) -> List[int]:
        """Obtain four coordinates from arguments or an interactive prompt.

        Args:
            args: Arguments supplied after the command name.

        Returns:
            Validated coordinate list.
        """
        tokens = list(args)
        if len(tokens) < 4:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens.extend(self._read(prompt).split())
        return self.parse_coordinates(tokens)

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        self._write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._read("> ")
            except (EOFError, KeyboardInterrupt):
                self._write("")
                break
            try:
                keep_running = self.handle_line(line)
            except Exception as exc:  # error recovery: never crash the loop
                logger.exception("Command failed: %s", line)
                self._write(f"Error: {exc}. Attempting state recovery...")
                issues = self.system.check_consistency()
                fixes = self.system.repair_state()
                self._write(f"Recovery: {len(issues)} issue(s) found, {len(fixes)} repair(s) made.")
                continue
            if not keep_running:
                break
        globalvar.set_value("system_running", False)

    def handle_line(self, line: str) -> bool:
        """Execute one command line.

        Args:
            line: Raw user input.

        Returns:
            False if the program should exit, True otherwise.
        """
        text = line.strip()
        if text == "!!":
            if not self._last_command:
                self._write("No previous command to repeat.")
                return True
            text = self._last_command
        cmd, args = self.parse_command(text)
        if not cmd:
            return True
        if cmd == "quit":
            globalvar.set_value("system_running", False)
            return False
        handler = self._commands.get(cmd)
        if handler is None:
            self._write(f"Unknown command '{cmd}'. Type 'help' for the list of commands.")
            return True
        self.history.append(text)
        self._last_command = text
        handler(args)
        return True

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and show the assigned rider's route.

        Args:
            args: Four coordinates, or empty to be prompted.
        """
        values = self._read_coordinates(args)
        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])
        result = self.system.submit_order(res_pos, cus_pos)
        order = result["order"]
        rider = result["rider"]
        self._write(f"Order #{order.id} created at tick {order.start_tick}.")
        self._write(f"Restaurant grid center: ({order.res_pos[0]}, {order.res_pos[1]})")
        self._write(f"Customer grid center  : ({order.cus_pos[0]}, {order.cus_pos[1]})")
        self._write("New rider added: yes" if result["new_rider"] else "New rider added: no")
        if rider is None:
            self._write(f"No rider available; order #{order.id} stays pending "
                        f"(funds: {self.system.funds}).")
            return
        route = PathPlanner.plan_route((rider.x, rider.y), [order.res_pos, order.cus_pos])
        self._write(f"Assigned to rider {rider.rider_id} (speed {rider.speed} units/tick, "
                    f"state {STATE_NAMES.get(rider.state, 'Unknown')}, "
                    f"{len(rider.orders)} order(s) queued).")
        self._write(self.display.render_route_summary(route, rider.speed))
        self._write(self.display.render_map(self.system.riders, self._active_orders(), route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot.

        Args:
            args: Ignored.
        """
        self._write(self.display.render_status(
            self.system.funds, self.system.tick_count, self.system.riders,
            len(self.system.orders.pending_orders())))

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table.

        Args:
            args: Ignored.
        """
        self._write(self.display.render_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider event history.

        Args:
            args: Ignored.
        """
        self._write(self.display.render_rider_history(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        self._write(self.display.render_map(self.system.riders, self._active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1-10000).

        Raises:
            ValueError: If the argument is not an integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("tick count must be between 1 and 10000")
        before = len(self.system.orders.completed_orders())
        for _ in range(count):
            self.system.tick()
        after = len(self.system.orders.completed_orders())
        self._write(f"Advanced {count} tick(s); now at tick {self.system.tick_count}. "
                    f"Funds: {self.system.funds}. Orders completed in this step: {after - before}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands.

        Args:
            args: Ignored.
        """
        if not self.history:
            self._write("No commands yet.")
            return
        for index, entry in enumerate(self.history, start=1):
            self._write(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the help text.

        Args:
            args: Ignored.
        """
        self._write(HELP_TEXT)

    def _active_orders(self) -> List[object]:
        """Return orders that are not yet completed (for map markers).

        Returns:
            List of active orders.
        """
        return [o for o in globalvar.get_value("orders", []) if o.status != ORDER_COMPLETED]
