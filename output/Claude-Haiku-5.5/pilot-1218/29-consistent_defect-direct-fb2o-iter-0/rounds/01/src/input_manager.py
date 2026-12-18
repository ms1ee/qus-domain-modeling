"""Command parsing, input validation and the interactive main loop."""

import logging
import re
from typing import Callable, Dict, List, Optional, Sequence

from constants import COORD_MAX, COORD_MIN, DEFAULT_STATE_PATH
from display import DisplayManager

try:  # enables line editing and arrow-key history where available
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Food Delivery Dispatch Simulator (8x8 grid, 800x800 units).\n"
    "Type 'help' for the command list."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant then customer coordinates, 0-1000).
                       Prompts for the four numbers when none are given.
  status (st)          Show system funds and every rider's status.
  orders (o)           Show all orders with timing and distance data.
  riders (r)           Show every recorded rider status change.
  map (m)              Show the ASCII map with riders and orders.
  tick (t) [n]         Advance the simulation by n ticks (default 1).
  save [file]          Save the system state as JSON.
  history              Show previously entered commands.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q, exit)       Exit the program.
Each loop iteration advances the simulation by one tick."""

COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]


class InputManager:
    """Parses user commands, validates input and drives the simulation loop."""

    def __init__(
        self,
        system: "SystemManager",  # noqa: F821 - imported lazily for typing only
        display: Optional[DisplayManager] = None,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: The SystemManager being controlled.
            display: Renderer; a default DisplayManager is created if omitted.
            input_func: Function used to read a line (injectable for testing).
            output_func: Function used to print output.
        """
        self.system = system
        self.display = display or DisplayManager()
        self._input = input_func
        self._output = output_func
        self.history: List[str] = []
        self._commands: Dict[str, Callable[[List[str]], None]] = {}
        table = (
            (("start", "s", "order"), self._cmd_start),
            (("status", "st"), self._cmd_status),
            (("orders", "o"), self._cmd_orders),
            (("riders", "r"), self._cmd_riders),
            (("map", "m"), self._cmd_map),
            (("tick", "t"), self._cmd_tick),
            (("save",), self._cmd_save),
            (("history",), self._cmd_history),
            (("help", "h", "?"), self._cmd_help),
            (("quit", "exit", "q"), self._cmd_quit),
        )
        for names, handler in table:
            for name in names:
                self._commands[name] = handler

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Four strings representing restaurant and customer coordinates.

        Returns:
            The four integers.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                value is outside [COORD_MIN, COORD_MAX].
        """
        if len(tokens) != 4:
            raise ValueError("start needs exactly 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be an integer, got '{token}'") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"{label} must be between {COORD_MIN} and {COORD_MAX}, got {value}")
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Loop and dispatch
    # ------------------------------------------------------------------
    def _print(self, text: str = "") -> None:
        """Write text via the output function."""
        self._output(text)

    def _advance(self, count: int) -> None:
        """Advance the simulation, recovering from unexpected errors."""
        for _ in range(count):
            try:
                self.system.tick()
            except Exception:  # keep the interactive session alive
                logger.exception("Tick failed; attempting recovery")
                self.system.recover()

    def run(self) -> None:
        """Run the interactive loop until the system stops running."""
        self._print(WELCOME_TEXT)
        while self.system.running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                self.system.running = False
                break
            self.execute(line)
            if self.system.running:
                self._advance(1)

    def execute(self, line: str) -> None:
        """Process one command line.

        Args:
            line: Raw user input.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.history:
                self._print("No previous command.")
                return
            text = self.history[-1]
            self._print(f"Repeating: {text}")
        self.history.append(text)
        parts = [p for p in re.split(r"[\s,]+", text) if p]
        command, args = parts[0].lower(), parts[1:]
        handler = self._commands.get(command)
        if handler is None:
            self._print(f"Unknown command '{command}'. Type 'help' for the list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self._print(f"Input error: {exc}")
        except Exception as exc:  # graceful recovery
            logger.exception("Command '%s' failed", text)
            self._print(f"Unexpected error: {exc}. Attempting state recovery.")
            self.system.recover()

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Submit an order, prompting for coordinates when not supplied."""
        if args:
            tokens = args
        else:
            tokens = [p for p in re.split(r"[\s,]+", self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").strip()) if p]
        coords = self.parse_coordinates(tokens)
        result = self.system.submit_order(coords)
        self._print(self.display.format_start_result(result))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self._print(self.display.format_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self._print(self.display.format_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show rider status-change history."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._print(self.display.render_map(self.system.riders, self.system.order_manager.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count must be an integer, got '{args[0]}'") from None
            if not 1 <= count <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        self._advance(count)
        self._print(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save state: {exc}")
            return
        self._print(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.history:
            self._print("No commands yet.")
            return
        self._print("\n".join(f"{i}: {cmd}" for i, cmd in enumerate(self.history, 1)))

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running = False
        self._print("Goodbye.")
