"""Command-line parsing, validation and dispatch for the simulator."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from path_planner import PathPlanner
from system import NoRiderAvailableError, SystemManager

LOGGER = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

WELCOME_TEXT = "Food Delivery Dispatch Simulator. Type 'help' for commands."

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant then customer coordinates 0-800)
  status  (st)         Show funds, riders and their orders
  orders  (o)          Show all orders
  riders  (r)          Show every rider status record
  map     (m)          Show the ASCII map with riders and active orders
  tick [n] (t)         Advance simulated time by n ticks (default 1)
  run                  Advance time until all riders are idle
  history (h?)         Show command history
  save [file]          Save state as JSON (default state.json)
  help                 Show this help
  quit / exit (q/x)    Leave the program
Shortcuts: '!!' repeats the last command, '!n' repeats history entry n."""


class InputManager:
    """Parses user commands and drives the SystemManager.

    Attributes:
        system: The system manager being controlled.
        display: Display manager used for output.
        command_history: Commands entered so far, in order.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: System manager to control.
            display: Display manager for rendering.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print text.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func

    def _print(self, text: str) -> None:
        """Write text through the configured output function."""
        self._output(text)

    def run(self) -> None:
        """Run the interactive main loop until the system stops."""
        self._print(WELCOME_TEXT)
        while self.system.is_running:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                self.system.stop()
                break
            self.handle_line(line)

    def handle_line(self, line: str) -> None:
        """Process one line of user input.

        Args:
            line: Raw input line.
        """
        text = (line or "").strip()
        if not text:
            return
        if text.startswith("!"):
            resolved = self._resolve_history(text)
            if resolved is None:
                return
            text = resolved
        self.command_history.append(text)
        parts = text.split()
        command = COMMAND_ALIASES.get(parts[0].lower(), parts[0].lower())
        args = parts[1:]
        handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        handler = handlers.get(command)
        if handler is None:
            self._print(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except NoRiderAvailableError as exc:
            self._print(f"Error: {exc}.")
        except ValueError as exc:
            self._print(f"Invalid input: {exc}.")
        except Exception:  # keep the simulation alive on unexpected failures
            LOGGER.exception("Unexpected error while running '%s'", command)
            self._print("Unexpected error; the system state was preserved.")

    def _resolve_history(self, text: str) -> Optional[str]:
        """Resolve '!!' and '!n' shortcuts to a previous command."""
        if text == "!!":
            if not self.command_history:
                self._print("No command history yet.")
                return None
            return self.command_history[-1]
        index_text = text[1:]
        if index_text.isdigit():
            index = int(index_text)
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._print(f"History entry {index} does not exist.")
            return None
        self._print(f"Unknown shortcut '{text}'.")
        return None

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Tokens typed by the user (commas or spaces accepted).

        Returns:
            List ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count, type or range of the values is invalid.
        """
        items = " ".join(tokens).replace(",", " ").split()
        if len(items) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(items)}"
            )
        values: List[int] = []
        for item in items:
            try:
                value = int(item)
            except ValueError:
                raise ValueError(f"'{item}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range {COORD_MIN}-{COORD_MAX}"
                )
            values.append(value)
        return values

    def cmd_start(self, args: List[str]) -> None:
        """Submit an order and show the assignment and projected route.

        Args:
            args: Optional four coordinates; prompts when omitted.
        """
        tokens = list(args)
        if not tokens:
            self._print(
                "Enter restaurant_x restaurant_y customer_x customer_y "
                "(blank line to cancel):"
            )
        while True:
            if not tokens:
                raw = self._input("start> ").strip()
                if not raw:
                    self._print("Order input cancelled.")
                    return
                tokens = raw.split()
            try:
                coords = self.parse_coordinates(tokens)
                break
            except ValueError as exc:
                self._print(f"Invalid input: {exc}. Please try again.")
                tokens = []

        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])
        order, rider, new_rider = self.system.submit_order(res_pos, cus_pos)

        planner = PathPlanner()
        res_center = (order.restaurant_x, order.restaurant_y)
        cus_center = (order.customer_x, order.customer_y)
        pickup = planner.plan(rider.position, res_center)
        delivery = planner.plan(res_center, cus_center)
        pickup_len = planner.path_length(rider.position, pickup)
        delivery_len = planner.path_length(res_center, delivery)
        total = pickup_len + delivery_len
        speed = max(rider.speed, 1)
        eta = math.ceil(total / speed)
        route = [rider.position] + pickup + delivery

        self._print(f"Order #{order.id} accepted at tick {order.start_time}.")
        self._print(
            f"  Restaurant: input {res_pos} -> grid cell "
            f"({res_pos[0] // 100}, {res_pos[1] // 100}), centre {res_center}"
        )
        self._print(
            f"  Customer:   input {cus_pos} -> grid cell "
            f"({cus_pos[0] // 100}, {cus_pos[1] // 100}), centre {cus_center}"
        )
        if new_rider:
            self._print(f"  New rider added: Rider #{rider.rider_id}")
        else:
            self._print("  New rider added: no")
        self._print(
            f"  Assigned rider: #{rider.rider_id} (state {rider.state}, "
            f"speed {rider.speed} units/tick, {len(rider.orders)} order(s) held)"
        )
        self._print(
            f"  Projected route: pickup {pickup_len} + delivery {delivery_len} "
            f"= {total} units, about {eta} tick(s)"
        )
        self._print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.active_orders(),
                route,
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self._print(self.display.format_status(self.system.status_snapshot()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders."""
        orders = [o.to_dict() for o in self.system.order_manager.orders]
        self._print(self.display.format_orders(orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status change records."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self._print(
            self.display.render_map(
                self.system.riders, self.system.order_manager.active_orders()
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (1-1000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        self._print(
            f"Advanced {count} tick(s). Now at tick {self.system.current_tick}, "
            f"funds {self.system.funds}, riders {len(self.system.riders)}."
        )

    def cmd_run(self, args: List[str]) -> None:
        """Advance time until all riders have finished their orders."""
        ticks = self.system.run_until_idle()
        self._print(
            f"Ran {ticks} tick(s). Tick {self.system.current_tick}, "
            f"funds {self.system.funds}."
        )

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._print("No command history yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"  {index:>3}  {command}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path (default ``state.json``).
        """
        path = args[0] if args else "state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save state: {exc}.")
            return
        self._print(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.system.stop()
        self._print("Goodbye.")
