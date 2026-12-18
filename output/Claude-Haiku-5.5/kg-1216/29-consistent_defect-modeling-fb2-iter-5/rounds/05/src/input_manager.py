"""Command-line parsing, validation and dispatch for the simulator."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import system as system_module
from display import DisplayManager
from order import OrderManager, find_best_rider_for_order
from order_model import COORD_MAX, COORD_MIN
from rider import Rider
from system import SystemManager

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 10000
DEFAULT_SAVE_PATH = "state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Prompts if omitted.
  status (st)          Show funds, riders and their orders.
  orders (o)           Show all order details.
  riders (r)           Show every rider status-change record.
  map (m)              Show the ASCII map with riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [path]          Save state as JSON (default state.json).
  history (hist)       Show command history.
  !!                   Repeat the last command.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Exit the program."""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers.

    Attributes:
        command_history: Executed command lines, oldest first.
    """

    ALIASES: Dict[str, str] = {
        "s": "start",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "hist": "history",
        "q": "quit",
        "x": "exit",
    }

    def __init__(
        self,
        system_manager: SystemManager,
        order_manager: OrderManager,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system_manager: The system manager.
            order_manager: The order manager.
            input_func: Function used to read a line (injectable for testing).
            output_func: Function used to write output.
        """
        self.system = system_manager
        self.orders = order_manager
        self.display = DisplayManager(system_manager, order_manager)
        self.input_func = input_func
        self.output_func = output_func
        self.command_history: List[str] = []
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        self._out("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self.input_func("> ")
            except (EOFError, KeyboardInterrupt):
                self._out("")
                break
            self.handle(line)
        self.system.running_state = False

    def handle(self, line: str) -> bool:
        """Process one command line.

        Args:
            line: Raw user input.

        Returns:
            True if the program should keep running.
        """
        text = (line or "").strip()
        if not text:
            return self.system.running_state
        if text == "!!":
            if not self.command_history:
                self._out("Error: no previous command to repeat.")
                return self.system.running_state
            text = self.command_history[-1]
            self._out(f"Repeating: {text}")

        self.command_history.append(text)
        tokens = text.split()
        name = self.ALIASES.get(tokens[0].lower(), tokens[0].lower())
        handler = self._handlers.get(name)
        if handler is None:
            self._out(f"Error: unknown command '{tokens[0]}'. Type 'help' for commands.")
            return self.system.running_state
        try:
            handler(tokens[1:])
        except Exception as exc:  # noqa: BLE001 - keep the session alive
            logger.exception("Command '%s' failed", text)
            self._out(f"Error: {exc}. Attempting state recovery...")
            self.system.repair_state()
        return self.system.running_state

    # ------------------------------------------------------------------ #
    # Validation helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_coordinate(token: str) -> int:
        """Parse and validate one coordinate token.

        Args:
            token: Text to parse.

        Returns:
            The integer coordinate.

        Raises:
            ValueError: If the token is not an integer or is out of range.
        """
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not COORD_MIN <= value <= COORD_MAX:
            raise ValueError(f"coordinate {value} out of range {COORD_MIN}-{COORD_MAX}")
        return value

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, recruit if needed, assign it and show the route."""
        tokens = list(args)
        if not tokens:
            self._out("Enter: restaurant_x restaurant_y customer_x customer_y (0-800), "
                      "or an empty line to cancel.")
            tokens = self.input_func("start> ").split()
            if not tokens:
                self._out("Order cancelled.")
                return
        if len(tokens) != 4:
            self._out("Error: expected exactly 4 integer coordinates.")
            return
        try:
            values = [self.parse_coordinate(t) for t in tokens]
        except ValueError as exc:
            self._out(f"Error: {exc}.")
            return

        res_input = (values[0], values[1])
        cus_input = (values[2], values[3])
        order = self.orders.create_order(res_input, cus_input)
        new_rider = self.system.maybe_recruit(len(self.orders.pending_orders()))
        rider = find_best_rider_for_order(order)
        if rider is None:
            self._out(f"Order #{order.id} is pending: no rider available.")
            return
        self.orders.assign_order(order, rider)

        self._out(f"Order #{order.id} created at tick {order.start_time}.")
        self._out(f"  Restaurant: input {res_input} -> grid point "
                  f"({order.restaurant_x}, {order.restaurant_y}), cell "
                  f"({order.restaurant_x // 100}, {order.restaurant_y // 100})")
        self._out(f"  Customer:   input {cus_input} -> grid point "
                  f"({order.customer_x}, {order.customer_y}), cell "
                  f"({order.customer_x // 100}, {order.customer_y // 100})")
        if new_rider is not None:
            self._out(f"  New rider added: R{new_rider.rider_id} "
                      f"(funds now {self.system.funds}).")
        else:
            self._out("  No new rider added.")
        self._out(f"  Assigned to rider R{rider.rider_id} at ({rider.x}, {rider.y}).")
        self._out_route(rider, order)

    def _out_route(self, rider: Rider, order) -> None:
        """Print the rider's route summary and the route map."""
        planner = self.display.planner
        points = planner.plan_route(
            (rider.x, rider.y), [order.restaurant_pos, order.customer_pos]
        )
        length = planner.route_length(points)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        self._out(f"  Route: rider -> restaurant -> customer, distance {length} units, "
                  f"speed {rider.speed} units/tick, estimated time {ticks} ticks "
                  f"(excluding queued orders).")
        self._out(self.display.render_map(points))

    def _cmd_status(self, args: Sequence[str]) -> None:
        """Show the status snapshot."""
        self._out(self.display.render_status())

    def _cmd_orders(self, args: Sequence[str]) -> None:
        """Show the order table."""
        self._out(self.display.render_orders())

    def _cmd_riders(self, args: Sequence[str]) -> None:
        """Show the rider event history."""
        self._out(self.display.render_riders())

    def _cmd_map(self, args: Sequence[str]) -> None:
        """Show the ASCII map."""
        self._out(self.display.render_map())

    def _cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        now = 0
        for _ in range(count):
            now = self.system.tick()
        self._out(f"Advanced {count} tick(s). Current time: {now}.")
        for rider in self.system.riders:
            self._out(f"  R{rider.rider_id}: ({rider.x}, {rider.y}) "
                      f"{STATE_TEXT.get(rider.state, 'unknown')}, active orders {rider.active_load()}")

    def _cmd_save(self, args: Sequence[str]) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        system_module.save_state(self.system, self.orders, path)
        self._out(f"State saved to {path}.")

    def _cmd_history(self, args: Sequence[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self._out("(no commands yet)")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._out(f"{index:>4}  {command}")

    def _cmd_help(self, args: Sequence[str]) -> None:
        """Show help text."""
        self._out(HELP_TEXT)

    def _cmd_quit(self, args: Sequence[str]) -> None:
        """Exit the program."""
        self._out("Goodbye.")
        self.system.stop()

    def _out(self, text: str) -> None:
        """Write a line of output."""
        self.output_func(text)


STATE_TEXT = {0: "idle", 1: "picking up", 2: "delivering"}
