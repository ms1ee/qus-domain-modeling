"""Command parsing, input validation and command dispatch."""

import logging
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from path_planner import MAP_SIZE

LOGGER = logging.getLogger(__name__)
COORD_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
MAX_STEP = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"
ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "n": "step",
    "t": "step",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}
HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant + customer, 0-800 each).
                       Without arguments you are prompted for the four values.
  status (st)          Show system funds, riders and their orders.
  orders (o)           Show all orders with time, distance and rider.
  riders (r)           Show every rider's status-change log.
  map (m)              Show the ASCII map with riders and open orders.
  step [n] (n, t)      Advance the simulation by n ticks (default 1).
  save [path] (sv)     Save state as JSON (default dispatch_state.json).
  history (hist)       List previously entered commands.
  !! / !<n>            Repeat the last command / the n-th command in history.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
Shortcut keys: arrow keys browse history when the readline module is available.
"""


def parse_coordinates(tokens: Sequence[str]) -> Tuple[int, int, int, int]:
    """Validate four integer coordinates given as text tokens.

    Args:
        tokens: Exactly four strings: restaurant x/y and customer x/y.

    Returns:
        A tuple ``(rx, ry, cx, cy)`` of validated integers.

    Raises:
        ValueError: If the count, type or range of a value is invalid.
    """
    if len(tokens) != 4:
        raise ValueError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
        )
    values: List[int] = []
    for name, token in zip(COORD_NAMES, tokens):
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{name} must be an integer, got '{token}'") from None
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{name} must be within 0-{MAP_SIZE}, got {value}")
        values.append(value)
    return values[0], values[1], values[2], values[3]


class InputManager:
    """Reads commands from the user and dispatches them to handlers.

    Attributes:
        command_history: Every executed command line, in order.
        system: The SystemManager instance.
        order_manager: The OrderManager instance.
        display: The DisplayManager instance.
    """

    def __init__(
        self,
        system: Any,
        order_manager: Any,
        display: Any,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[..., None]] = None,
    ) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_func: Optional replacement for ``input`` (useful in tests).
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func or input
        self._print = output_func or print
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "help": self._cmd_help,
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "step": self._cmd_step,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }
        self._setup_readline()

    @staticmethod
    def _setup_readline() -> None:
        """Enable line editing and arrow-key history when available."""
        try:
            import readline  # noqa: F401  pylint: disable=unused-import
        except ImportError:
            LOGGER.debug("readline not available; history keys disabled")

    def run(self) -> None:
        """Run the interactive command loop until the system stops.

        Errors raised by a command are reported and the loop continues, so
        the system state is preserved.
        """
        self._print("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            try:
                self.handle_command(line)
            except Exception as exc:  # keep the loop alive on any failure
                LOGGER.exception("command failed: %s", line)
                self._print(f"Error: {exc}. System state preserved.")

    def handle_command(self, line: str) -> None:
        """Parse and execute a single command line.

        Args:
            line: Raw text entered by the user.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!" or (text.startswith("!") and text[1:].isdigit()):
            text = self._resolve_history(text)
            if text is None:
                return
        self.command_history.append(text)
        tokens = text.split()
        name = ALIASES.get(tokens[0].lower(), tokens[0].lower())
        handler = self._commands.get(name)
        if handler is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        handler(tokens[1:])

    def _resolve_history(self, text: str) -> Optional[str]:
        """Expand ``!!`` or ``!n`` into a previously entered command."""
        if not self.command_history:
            self._print("No commands in history yet.")
            return None
        if text == "!!":
            return self.command_history[-1]
        index = int(text[1:])
        if not 1 <= index <= len(self.command_history):
            self._print(f"No history entry {index}.")
            return None
        return self.command_history[index - 1]

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        self._print(HELP_TEXT)

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and assign a rider."""
        if not args:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            args = self._input(prompt).split()
        try:
            rx, ry, cx, cy = parse_coordinates(args)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}")
            return
        try:
            result = self.order_manager.submit((rx, ry), (cx, cy))
        except (RuntimeError, ValueError) as exc:
            self._print(f"Cannot accept order: {exc}")
            return
        self._print(
            self.display.format_assignment(
                result, self.system.riders, self.order_manager.orders
            )
        )

    def _cmd_status(self, _args: List[str]) -> None:
        """Print the system status snapshot."""
        self._print(self.display.format_status(self.system))

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print the order table."""
        self._print(self.display.format_orders(self.order_manager.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print the rider status-change logs."""
        self._print(self.display.format_riders_log(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map of riders and open orders."""
        self._print(
            self.display.render_map(
                self.system.riders, orders=self.order_manager.orders
            )
        )

    def _cmd_step(self, args: List[str]) -> None:
        """Advance the simulation clock by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"Invalid tick count '{args[0]}'.")
                return
            if not 1 <= count <= MAX_STEP:
                self._print(f"Tick count must be between 1 and {MAX_STEP}.")
                return
        self.system.step(count)
        states = ", ".join(
            f"#{r.rider_id}:{r.status_name}" for r in self.system.riders
        ) or "no riders"
        self._print(f"Advanced {count} tick(s); now at tick {self.system.current_tick}.")
        self._print(f"Rider states: {states}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        if self.system.save_state(path):
            self._print(f"State saved to {path}.")
        else:
            self._print(f"Could not write state to {path}.")

    def _cmd_history(self, _args: List[str]) -> None:
        """Print the numbered command history."""
        if not self.command_history:
            self._print("No commands in history yet.")
            return
        for number, command in enumerate(self.command_history, start=1):
            self._print(f"{number:>4}  {command}")

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self._print("Goodbye.")
