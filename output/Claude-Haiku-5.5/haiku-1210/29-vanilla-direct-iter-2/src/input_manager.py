"""Command-line interface: command parsing, validation and dispatch."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from order_model import MAP_SIZE, STATUS_COMPLETED
from rider import Rider
from system import SystemManager

try:  # Enables arrow-key editing and history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - e.g. Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

MAX_TICKS_PER_ORDER = 2000
MAX_MANUAL_TICKS = 10000
DEFAULT_SAVE_PATH = "dispatch_state.json"

WELCOME = ("Food Delivery Dispatch Simulator. Type 'help' for commands. "
           "Coordinates range 0-800.")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates
  status               (st) Funds, pending orders, riders and their orders
  orders               (o)  Details of all orders
  riders               (r)  Status-change log of all riders
  map                  (m)  ASCII map with riders and orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [path]          (sv) Save state to a JSON file
  history              (hi) Show command history
  !!                        Repeat the last command
  help                 (h)  Show this help
  quit / exit          (q)  Exit the program"""


class InputManager:
    """Parses user commands, validates input and runs the command loop."""

    ALIASES: Dict[str, str] = {
        "s": "start", "start": "start",
        "st": "status", "status": "status",
        "o": "orders", "orders": "orders",
        "r": "riders", "riders": "riders",
        "m": "map", "map": "map",
        "t": "tick", "tick": "tick",
        "sv": "save", "save": "save",
        "hi": "history", "history": "history",
        "h": "help", "help": "help",
        "q": "quit", "quit": "quit", "exit": "quit",
    }

    def __init__(self, system: SystemManager,
                 display: Optional[DisplayManager] = None,
                 input_func: Callable[[str], str] = input,
                 output: Callable[..., None] = print) -> None:
        """Create the input manager.

        Args:
            system: The system manager that owns riders, funds and time.
            display: Display helper (created if omitted).
            input_func: Function used to read a line of input.
            output: Function used to print output.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.input_func = input_func
        self.output = output
        self.history: List[str] = []
        self.last_command: Optional[str] = None

    def _print(self, text: str = "") -> None:
        """Print text through the configured output function."""
        self.output(text)

    # ------------------------------------------------------------------
    # Parsing and validation
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(text: str) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            text: Input such as ``"100 200 300 400"`` or ``"100,200,300,400"``.

        Returns:
            The four integers ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: If the count, type or range of any value is invalid.
        """
        parts = text.replace(",", " ").split()
        if len(parts) != 4:
            raise ValueError("expected exactly four integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for part in parts:
            try:
                value = int(part)
            except ValueError:
                raise ValueError(f"'{part}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self._print(WELCOME)
        while globalvar.get_value("running", True):
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self._cmd_quit("")
                break
            command_line = line.strip()
            if not command_line:
                continue
            if command_line == "!!":
                if self.last_command is None:
                    self._print("No previous command to repeat.")
                    continue
                command_line = self.last_command
            self.history.append(command_line)
            self.last_command = command_line
            try:
                keep_running = self.dispatch(command_line)
            except Exception as exc:  # noqa: BLE001 - keep the CLI alive
                logger.exception("Command failed: %s", command_line)
                self._print(f"Error: {exc}. The system state was kept; "
                            "please try again.")
                keep_running = True
            if not keep_running:
                break
        globalvar.set_value("running", False)

    def dispatch(self, line: str) -> bool:
        """Execute one command line.

        Args:
            line: The raw command text.

        Returns:
            False when the program should exit, True otherwise.
        """
        parts = line.split(maxsplit=1)
        word = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""
        name = self.ALIASES.get(word)
        if name is None:
            self._print(f"Unknown command '{word}'. Type 'help' for the list.")
            return True
        handler = getattr(self, f"_cmd_{name}")
        return handler(args) is not False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _find_rider(rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in globalvar.get_value("riders") or []:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def _cmd_start(self, args: str) -> None:
        """Create an order from restaurant and customer coordinates."""
        values: Optional[List[int]] = None
        if args.strip():
            try:
                values = self.parse_coordinates(args)
            except ValueError as exc:
                self._print(f"Invalid input: {exc}")
                return
        while values is None:
            text = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y "
                "(blank to cancel): ")
            if not text.strip():
                self._print("Order cancelled.")
                return
            try:
                values = self.parse_coordinates(text)
            except ValueError as exc:
                self._print(f"Invalid input: {exc}. Please try again.")

        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])
        riders_before = len(globalvar.get_value("riders") or [])
        order = self.system.order_manager.create_order(res_pos, cus_pos)
        self.system.process_pending()
        new_rider = len(globalvar.get_value("riders") or []) > riders_before

        if order.rider_id is None:
            self._print(f"Order #{order.id} is pending: no rider is available "
                        f"and funds are insufficient to recruit one "
                        f"(funds={self.system.funds}).")
            return

        rider = self._find_rider(order.rider_id)
        if rider is None:
            self._print("System state error: assigned rider not found.")
            return

        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"Restaurant grid point: {order.res_pos}  "
                    f"Customer grid point: {order.cus_pos}")
        if new_rider:
            self._print(f"New rider recruited: R{rider.rider_id} "
                        f"(funds now {self.system.funds}).")
        else:
            self._print("No new rider recruited.")
        self._print(f"Assigned rider: R{rider.rider_id}")

        route = [(rider.x, rider.y)]
        ticks = 0
        while order.status != STATUS_COMPLETED and ticks < MAX_TICKS_PER_ORDER:
            self.system.tick()
            ticks += 1
            route.append((rider.x, rider.y))

        if order.status != STATUS_COMPLETED:
            self._print(f"Order #{order.id} not completed after "
                        f"{MAX_TICKS_PER_ORDER} ticks; check 'status'.")
            return
        self._print(self.display.render_route(route, rider, ticks))
        self._print(f"Order #{order.id} delivered in {order.time_taken} ticks "
                    f"(distance {order.distance}).")

    def _cmd_status(self, args: str) -> None:
        """Show the system status snapshot."""
        self._print(self.display.format_status(
            funds=self.system.funds,
            tick=self.system.tick_count,
            riders=list(globalvar.get_value("riders") or []),
            pending=self.system.order_manager.pending_count()))

    def _cmd_orders(self, args: str) -> None:
        """Show details of all orders."""
        self._print(self.display.format_orders(
            list(globalvar.get_value("orders") or [])))

    def _cmd_riders(self, args: str) -> None:
        """Show the status-change log of all riders."""
        self._print(self.display.format_rider_log(
            list(globalvar.get_value("riders") or [])))

    def _cmd_map(self, args: str) -> None:
        """Show the ASCII map with riders and active orders."""
        self._print(self.display.render_map())

    def _cmd_tick(self, args: str) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args.strip():
            try:
                count = int(args.strip())
            except ValueError:
                self._print("Tick count must be an integer.")
                return
            if not 1 <= count <= MAX_MANUAL_TICKS:
                self._print(f"Tick count must be between 1 and {MAX_MANUAL_TICKS}.")
                return
        for _ in range(count):
            self.system.tick()
        self._print(f"Advanced {count} tick(s). Current tick: "
                    f"{self.system.tick_count}, funds: {self.system.funds}.")

    def _cmd_save(self, args: str) -> None:
        """Save the system state to a JSON file."""
        path = args.strip() or DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save state to '{path}': {exc}")
            return
        self._print(f"State saved to {path}.")

    def _cmd_history(self, args: str) -> None:
        """Show the command history."""
        if not self.history:
            self._print("History is empty.")
            return
        for index, command in enumerate(self.history, start=1):
            self._print(f"{index:>4}  {command}")

    def _cmd_help(self, args: str) -> None:
        """Show the help text."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: str) -> bool:
        """Exit the program."""
        globalvar.set_value("running", False)
        self._print("Goodbye.")
        return False
