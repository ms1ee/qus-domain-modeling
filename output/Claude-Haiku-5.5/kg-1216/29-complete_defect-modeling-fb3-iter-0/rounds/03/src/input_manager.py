"""Command parsing, input validation and the interactive command loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from config import get_config
from display import DisplayManager
from globalvar import get_value, set_value
from order import OrderManager
from persistence import save_state
from rider import STATE_NAMES
from system import SystemManager

LOGGER = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x,y then customer x,y, 0-800)
  status               Show funds, tick, riders and their orders
  orders               Show all orders with timing and assignment
  riders               Show every recorded rider status change
  map                  Show the ASCII map with riders and orders
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save state to a JSON file (default dispatch_state.json)
  history              Show the command history
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s=start st=status o=orders r=riders m=map t=tick h=help
           q/x=quit  !!=repeat last command"""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers.

    Attributes:
        command_history: Every non-empty command line entered, in order.
    """

    ALIASES: Dict[str, str] = {
        "s": "start", "st": "status", "o": "orders", "r": "riders",
        "m": "map", "t": "tick", "h": "help", "?": "help",
        "q": "quit", "x": "exit",
    }

    def __init__(self, display: Optional[DisplayManager] = None,
                 input_fn: Callable[[str], str] = input,
                 output_fn: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            display: Renderer used for output (created if omitted).
            input_fn: Function used to read a line (injectable for tests).
            output_fn: Function used to print output.
        """
        self.display = display or DisplayManager()
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.command_history: List[str] = []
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

    # ------------------------------------------------------------------
    # Parsing and validation
    # ------------------------------------------------------------------
    @staticmethod
    def parse_command(line: str) -> Tuple[str, List[str]]:
        """Split a command line into a lower-case command and arguments."""
        parts = line.strip().split()
        if not parts:
            return "", []
        return parts[0].lower(), parts[1:]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-map_size.

        Raises:
            ValueError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        limit = int(get_config("map_size"))
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= limit:
                raise ValueError(f"coordinate {value} out of range 0-{limit}")
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while SystemManager.is_running():
            try:
                raw = self.input_fn("> ")
            except (EOFError, KeyboardInterrupt):
                self._out("")
                break
            line = (raw or "").strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._out("No previous command.")
                    continue
                line = self.command_history[-1]
                self._out(f"Repeating: {line}")
            self.command_history.append(line)
            try:
                self.dispatch(line)
            except Exception:  # Error recovery: keep the simulator alive
                LOGGER.exception("Unexpected error while handling %r", line)
                self._out("An unexpected error occurred; the system state was kept.")
        SystemManager.stop()
        self._out("Goodbye.")

    def dispatch(self, line: str) -> None:
        """Execute one command line."""
        command, args = self.parse_command(line)
        command = self.ALIASES.get(command, command)
        handler = self._handlers.get(command)
        if handler is None:
            self._out(f"Unknown command '{command}'. Type 'help' for commands.")
            return
        handler(args)

    def _out(self, text: str) -> None:
        """Write text using the configured output function."""
        self.output_fn(text)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _prompt_coordinates(self) -> Optional[List[int]]:
        """Interactively ask for four coordinates; blank input cancels."""
        while True:
            line = self.input_fn("Enter restaurant_x restaurant_y customer_x "
                                 "customer_y (blank to cancel): ").strip()
            if not line:
                self._out("Order cancelled.")
                return None
            try:
                return self.parse_coordinates(line.split())
            except ValueError as exc:
                self._out(f"Invalid input: {exc}")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and report the assignment and route."""
        tokens: Optional[List[str]] = args
        if not args:
            coords = self._prompt_coordinates()
            if coords is None:
                return
        else:
            try:
                coords = self.parse_coordinates(args)
            except ValueError as exc:
                self._out(f"Invalid input: {exc}")
                return
        try:
            result = SystemManager.submit_order(*coords)
        except (TypeError, ValueError) as exc:
            self._out(f"Invalid input: {exc}")
            return
        order = result["order"]
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        self._out(f"Order #{order.id} created at tick {order.start_time}.")
        self._out(f"Restaurant grid centre: ({rx}, {ry})")
        self._out(f"Customer grid centre: ({cx}, {cy})")
        if result["new_rider"]:
            ids = ", ".join(str(i) for i in result["new_rider_ids"])
            self._out(f"New rider added: yes (rider {ids})")
        else:
            self._out("New rider added: no")
        rider = result["rider"]
        if rider is None:
            self._out("No rider available yet; the order is pending.")
        else:
            self._out(f"Assigned to rider {rider.rider_id} "
                      f"(state: {rider.state_name}, speed {rider.speed} units/tick)")
            self._out(self.display.render_route(rider, order))

    def cmd_status(self, args: List[str]) -> None:
        """Show a snapshot of the simulation."""
        for issue in SystemManager.check_consistency():
            self._out(f"Consistency fix: {issue}")
        pending = get_value("pending_orders") or []
        self._out(self.display.format_status(SystemManager.funds(),
                                             SystemManager.current_tick(),
                                             SystemManager.riders(),
                                             len(pending)))

    def cmd_orders(self, args: List[str]) -> None:
        """List all orders."""
        self._out(self.display.format_orders(OrderManager().orders))

    def cmd_riders(self, args: List[str]) -> None:
        """List the status change log of every rider."""
        self._out(self.display.format_rider_log(SystemManager.riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Render the current map with riders and active orders."""
        self._out(self.display.render_map(riders=SystemManager.riders(),
                                          orders=OrderManager().orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._out("Tick count must be an integer.")
                return
        if not 1 <= count <= 1000:
            self._out("Tick count must be between 1 and 1000.")
            return
        before = len(OrderManager().completed_orders())
        for _ in range(count):
            SystemManager.tick()
        after = len(OrderManager().completed_orders())
        self._out(f"Advanced {count} tick(s). Current tick: {SystemManager.current_tick()}. "
                  f"Orders delivered in this step: {after - before}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            save_state(path)
            self._out(f"State saved to {path}.")
        except OSError as exc:
            self._out(f"Could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._out("No commands yet.")
            return
        for idx, line in enumerate(self.command_history, start=1):
            self._out(f"{idx}: {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print help text."""
        self._out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        SystemManager.stop()
