"""Command-line interaction: command parsing, validation and dispatch."""

import logging
import math
from typing import Callable, Dict, List

try:
    from . import globalvar
    from .config import DEFAULT_SAVE_FILE, MAX_TICKS_PER_COMMAND
    from .display import DisplayManager
    from .order import OrderManager
    from .order_model import validate_coordinate
    from .persistence import save_state
    from .system import SystemManager
except ImportError:  # pragma: no cover - executed when run as top-level module
    import globalvar
    from config import DEFAULT_SAVE_FILE, MAX_TICKS_PER_COMMAND
    from display import DisplayManager
    from order import OrderManager
    from order_model import validate_coordinate
    from persistence import save_state
    from system import SystemManager

logger = logging.getLogger(__name__)

BANNER = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Type 'help' for commands. Each tick advances with 'tick'."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]   Create an order (restaurant then customer, 0-800)
  status               [st]  Funds, riders and their orders
  orders               [o]   All orders with timing and distance
  riders               [r]   Status-change log for every rider
  map                  [m]   ASCII map with riders and active orders
  tick [n]             [t]   Advance simulated time by n ticks (default 1)
  save [file]                Save state to JSON (default dispatch_state.json)
  history              [hi]  Show command history
  !!                         Repeat the previous command
  help                 [h]   Show this help
  quit                 [q]   Exit the program (also: exit)"""


class InputManager:
    """Parses user commands, validates input and runs the interactive loop."""

    def __init__(self) -> None:
        """Create the input manager with its collaborators."""
        self.system = SystemManager()
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "s": self._cmd_start,
            "status": self._cmd_status,
            "st": self._cmd_status,
            "orders": self._cmd_orders,
            "o": self._cmd_orders,
            "riders": self._cmd_riders,
            "r": self._cmd_riders,
            "map": self._cmd_map,
            "m": self._cmd_map,
            "tick": self._cmd_tick,
            "t": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "hi": self._cmd_history,
            "help": self._cmd_help,
            "h": self._cmd_help,
            "?": self._cmd_help,
            "quit": self._cmd_quit,
            "q": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Raw string tokens.

        Returns:
            Four integers in the range 0-800.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integer coordinates: restaurant_x restaurant_y customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            values.append(validate_coordinate(number))
        return values

    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        self._setup_readline()
        print(BANNER)
        while self.system.is_running():
            try:
                line = input("dispatch> ")
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nInterrupted. Type 'quit' to exit.")
                continue

            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.history:
                    print("No previous command.")
                    continue
                line = self.history[-1]
                print(f"Repeating: {line}")
            self.history.append(line)

            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. Checking system state...")
                for issue in self.system.check_consistency(repair=True):
                    print(f"  repaired: {issue}")
        print("Session ended.")

    def execute(self, line: str) -> None:
        """Parse and run a single command line.

        Args:
            line: The raw command text.

        Raises:
            ValueError: If the command is unknown or its arguments are invalid.
        """
        tokens = line.split()
        command = tokens[0].lower()
        args = tokens[1:]
        handler = self._handlers.get(command)
        if handler is None:
            raise ValueError(f"unknown command '{command}'. Type 'help' for options.")
        handler(args)

    def _setup_readline(self) -> None:
        """Enable line editing and arrow-key history when readline is available."""
        try:
            import readline  # noqa: F401  (imported for side effects)
        except ImportError:
            logger.debug("readline not available; history recall via '!!' only")

    def _cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order from four coordinates."""
        if not args:
            args = input("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        values = self.parse_coordinates(args)
        order = self.order_manager.create_order(values)
        try:
            rider, new_rider = self.order_manager.dispatch(order)
        except RuntimeError as exc:
            raise ValueError(str(exc)) from None

        route = self.order_manager.planner.plan_multi(
            rider.position, [order.res_pos, order.cus_pos]
        )
        eta = math.ceil(order.distance / rider.speed) if rider.speed else 0
        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant grid point: ({order.res_pos[0]}, {order.res_pos[1]})")
        print(f"  Customer grid point:   ({order.cus_pos[0]}, {order.cus_pos[1]})")
        if new_rider:
            newest = self.system.get_riders()[-1]
            print(
                f"  New rider added: #{newest.rider_id} "
                f"(cost {self._recruit_cost()}, funds now {self.system.get_funds()})"
            )
        else:
            print("  New rider added: no")
        print(
            f"  Assigned rider: #{rider.rider_id}, speed {rider.speed} units/tick, "
            f"route {order.distance} units, estimated {eta} tick(s)"
        )
        print(self.display.render_map(route=[rider.position] + route))

    @staticmethod
    def _recruit_cost() -> int:
        """Return the configured rider recruitment cost."""
        from config import RIDER_RECRUIT_COST  # local import keeps names consistent

        return RIDER_RECRUIT_COST

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.status_text())

    def _cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.orders_text())

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the rider event log."""
        print(self.display.riders_text())

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.step()
        print(f"Advanced {count} tick(s). Current tick: {self.system.get_tick()}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        try:
            saved = save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save state: {exc}") from None
        print(f"State saved to {saved}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the numbered command history."""
        if not self.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.history, start=1):
            print(f"  {index:>3}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")
