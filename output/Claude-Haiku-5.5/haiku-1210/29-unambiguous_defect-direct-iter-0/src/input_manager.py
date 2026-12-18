"""Command parsing, input validation, history, and command dispatch."""

import logging
import math
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from order import OrderManager
from path_planner import MAP_SIZE, PathPlanner, validate_coordinate
from system import SystemManager

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (a) Create an order from restaurant and customer coordinates
  status               (s) System funds, time, and every rider's state
  orders               (o) Details for all orders
  riders               (r) Log of every rider status change
  map                  (m) ASCII map of riders and active orders
  tick [n]             (t) Advance the simulation by n ticks (default 1)
  finish               (f) Run the simulation until all orders are delivered
  check                    Verify system state consistency
  save [path]              Save state to JSON (default dispatch_state.json)
  load [path]              Load state from JSON
  history              (hist) Show command history
  !!  /  !N                Repeat the last command or the N-th history entry
  help                 (h) Show this help
  quit                 (q, exit) Exit the program"""

COORD_LABELS = ["restaurant x", "restaurant y", "customer x", "customer y"]
DEFAULT_STATE_FILE = "dispatch_state.json"


class InputManager:
    """Reads commands from the user and runs the matching handler."""

    def __init__(
        self,
        system: SystemManager,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[[str], None]] = None,
    ) -> None:
        """Create the command interface.

        Args:
            system: The system manager that owns riders and funds.
            input_func: Function used to read lines. Defaults to ``input``.
            output_func: Function used to print lines. Defaults to ``print``.
        """
        self.system = system
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._input = input_func or input
        self._output = output_func or print
        self.history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "finish": self._cmd_finish,
            "check": self._cmd_check,
            "save": self._cmd_save,
            "load": self._cmd_load,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }
        self._aliases = {
            "a": "start",
            "s": "status",
            "o": "orders",
            "r": "riders",
            "m": "map",
            "t": "tick",
            "f": "finish",
            "hist": "history",
            "h": "help",
            "?": "help",
            "q": "quit",
            "exit": "quit",
        }

    def run(self) -> None:
        """Run the interactive loop until the user quits or input ends."""
        try:
            import readline  # noqa: F401 - enables arrow-key history when available
        except ImportError:
            pass
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        try:
            while globalvar.get_value("running"):
                try:
                    raw = self._input("dispatch> ")
                except EOFError:
                    break
                line = self._expand_history(raw.strip())
                if not line:
                    continue
                self.history.append(line)
                if len(self.history) > 200:
                    del self.history[: len(self.history) - 200]
                try:
                    self.execute(line)
                except ValueError as exc:
                    self._out(f"Error: {exc}")
                except EOFError:
                    break
                except Exception:  # noqa: BLE001 - keep the session alive
                    logger.exception("Unexpected error executing %r", line)
                    self._out("Unexpected internal error. State preserved; see dispatch.log.")
        except KeyboardInterrupt:
            self._out("\nInterrupted.")
        finally:
            globalvar.set_value("running", False)

    def execute(self, line: str) -> None:
        """Parse one command line and call its handler.

        Args:
            line: Command text.

        Raises:
            ValueError: If the command is unknown or its arguments are invalid.
        """
        tokens = line.split()
        if not tokens:
            return
        name = self._resolve(tokens[0])
        if name is None:
            raise ValueError(f"unknown command '{tokens[0]}'. Type 'help' for commands.")
        self._handlers[name](tokens[1:])

    def _resolve(self, token: str) -> Optional[str]:
        """Map a command token or alias to a handler name."""
        lowered = token.lower()
        if lowered in self._handlers:
            return lowered
        return self._aliases.get(lowered)

    def _expand_history(self, line: str) -> str:
        """Expand '!!' and '!N' history references.

        Args:
            line: Raw input line.

        Returns:
            The expanded command text, or the original line if not a reference.

        Raises:
            ValueError: If the reference is invalid.
        """
        if line == "!!":
            if not self.history:
                raise ValueError("no previous command")
            return self.history[-1]
        if line.startswith("!") and line[1:].isdigit():
            index = int(line[1:]) - 1
            if not 0 <= index < len(self.history):
                raise ValueError(f"no history entry {line[1:]}")
            return self.history[index]
        return line

    def _out(self, text: str) -> None:
        """Print text through the configured output function."""
        self._output(text)

    def _ask_coordinate(self, label: str) -> int:
        """Prompt until a valid coordinate is entered.

        Args:
            label: Name shown in the prompt.

        Returns:
            Validated coordinate integer.
        """
        while True:
            raw = self._input(f"  {label} (0-{MAP_SIZE}): ")
            try:
                return validate_coordinate(raw.strip(), label)
            except ValueError as exc:
                self._out(f"Invalid input: {exc}. Please enter an integer.")

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it."""
        if not args:
            values = [self._ask_coordinate(label) for label in COORD_LABELS]
        elif len(args) == 4:
            values = [validate_coordinate(a, label) for a, label in zip(args, COORD_LABELS)]
        else:
            raise ValueError(
                "start needs 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )

        res_pos = (values[0], values[1])
        cus_pos = (values[2], values[3])
        order = self.orders.create_order(res_pos, cus_pos)
        rider, recruited = self.system.dispatch_order(order)
        self._out(f"Order #{order.id} created at time {order.start_time}.")
        self._out(
            f"  Restaurant: input {order.raw_res_pos} -> grid point {order.res_pos} "
            f"{self.display.grid_cell(order.res_pos)}"
        )
        self._out(
            f"  Customer:   input {order.raw_cus_pos} -> grid point {order.cus_pos} "
            f"{self.display.grid_cell(order.cus_pos)}"
        )
        self._out(f"  Delivery distance: {order.distance} units")
        if rider is None:
            self._out("No rider available: recruitment failed (insufficient funds or rider cap).")
            return
        if recruited:
            self._out(f"New rider #{rider.rider_id} recruited.")
        else:
            self._out(f"Order assigned to existing rider #{rider.rider_id}.")

        riders = self.system.riders
        route = self.planner.route_multi(rider.position, [order.res_pos, order.cus_pos])
        to_pickup = self.planner.path_length(rider.position, order.res_pos)
        eta_pickup = math.ceil(to_pickup / max(1, rider.speed))
        self._out(self.display.route_summary(rider, order, len(route), eta_pickup))
        self._out(self.display.render_map(riders, [order], route))

    def _cmd_status(self, args: List[str]) -> None:
        """Show funds, time, and rider details."""
        self._out(self.display.status_text(self.system.time, self.system.funds, self.system.riders))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all order details."""
        self._out(self.display.orders_text(self.orders.history, self.system.time))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the log of all rider status changes."""
        self._out(self.display.riders_log_text(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self._out(
            self.display.render_map(self.system.riders, self.orders.active_orders())
        )

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
            if not 1 <= count <= 10000:
                raise ValueError("tick count must be between 1 and 10000")
        before = sum(1 for o in self.orders.history if o.status == "completed")
        for _ in range(count):
            self.system.tick()
        after = sum(1 for o in self.orders.history if o.status == "completed")
        self._out(
            f"Advanced {count} tick(s). Time={self.system.time}, "
            f"funds={self.system.funds}, newly delivered={after - before}."
        )

    def _cmd_finish(self, args: List[str]) -> None:
        """Run the simulation until all assigned orders are delivered."""
        ticks = self.system.run_until_idle()
        self._out(
            f"Finished after {ticks} tick(s). Time={self.system.time}, "
            f"funds={self.system.funds}."
        )

    def _cmd_check(self, args: List[str]) -> None:
        """Run state consistency checks."""
        issues = self.system.check_consistency()
        if not issues:
            self._out("System state is consistent.")
        else:
            self._out("Consistency issues found:")
            for issue in issues:
                self._out(f"  - {issue}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save to {path}: {exc}") from exc
        self._out(f"State saved to {path}.")

    def _cmd_load(self, args: List[str]) -> None:
        """Load state from a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.load_state(path)
        except OSError as exc:
            raise ValueError(f"could not read {path}: {exc}") from exc
        self._out(f"State loaded from {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """List recent commands."""
        if not self.history:
            self._out("No history yet.")
            return
        for index, line in enumerate(self.history, start=1):
            self._out(f"  {index:>3}  {line}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        self._out(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Exit the program."""
        globalvar.set_value("running", False)
        self._out("Goodbye.")
