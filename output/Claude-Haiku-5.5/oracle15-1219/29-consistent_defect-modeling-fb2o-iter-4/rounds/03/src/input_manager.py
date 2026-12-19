"""Command parsing, validation and the interactive main loop.

Commands:
    start [rx ry cx cy]  Submit an order (prompts when arguments are missing).
    status               Funds, riders and their orders.
    orders               Details for every order.
    riders               Status-change history of every rider.
    map                  ASCII map with riders and orders.
    tick [n]             Advance the simulation n extra ticks.
    save [path]          Save the system state as JSON.
    history              Show command history.
    help                 Show this help.
    quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, t, h, ?, sv, hist, q, e and '!!' (repeat last).
"""

import logging
from typing import Callable, Dict, List, Optional

from order import COORD_MAX, COORD_MIN

logger = logging.getLogger("dispatch.input")

ALIASES: Dict[str, str] = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "sv": "save",
    "hist": "history",
    "q": "quit",
    "e": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant x y, customer x y; 0-1000)
  status               Show system funds, riders and their orders
  orders               Show details for all orders
  riders               Show every rider status change
  map                  Show the ASCII map
  tick [n]             Advance time by n extra ticks (each command also advances 1)
  save [path]          Save state to JSON (default simulation_state.json)
  history              Show command history
  help                 Show this help
  quit | exit          Exit the program
Shortcuts: s st o r m t h ? sv hist q e, '!!' repeats the last command."""

MAX_EXTRA_TICKS = 1000


class InputManager:
    """Parses user commands and dispatches them to the system."""

    def __init__(self, system, order_manager, display) -> None:
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history: List[str] = []
        self._time_consumed = False
        self._handlers: Dict[str, Callable] = {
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

    # ------------------------------------------------------------- parsing
    @staticmethod
    def parse_coordinates(tokens: List[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Raw text tokens.

        Returns:
            List of four integers in range.

        Raises:
            ValueError: On wrong count, non-integer text or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 coordinates: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not COORD_MIN <= value <= COORD_MAX:
                raise ValueError(f"coordinate {value} is outside "
                                 f"{COORD_MIN}-{COORD_MAX}")
            values.append(value)
        return values

    # ------------------------------------------------------------ main loop
    def run(self, input_func: Callable[[str], str] = input,
            output: Callable[[str], None] = print) -> None:
        """Run the interactive loop until the system stops.

        Each loop iteration executes one command and then advances the
        simulation by one tick (unless the command already consumed time).

        Args:
            input_func: Function used to read a line (injectable for tests).
            output: Function used to print text.
        """
        output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = input_func("> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                self.system.stop()
                break
            line = (raw or "").strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    output("No previous command.")
                    continue
                line = self.command_history[-1]
                output(f"Repeating: {line}")
            self.command_history.append(line)
            self._time_consumed = False
            try:
                self.execute(line, input_func, output)
            except ValueError as exc:
                output(f"Input error: {exc}")
            except Exception as exc:  # keep the simulator alive
                logger.exception("Command failed: %s", line)
                output(f"Unexpected error: {exc}. System state preserved.")
            if self.system.is_running and not self._time_consumed:
                self.advance(1)
            if self.system.is_running:
                issues = self.system.check_consistency()
                for issue in issues:
                    logger.warning("Consistency issue: %s", issue)

    def advance(self, ticks: int) -> None:
        """Advance the simulation and dispatch pending orders.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            self.system.tick()
            self.order_manager.dispatch_pending()

    def execute(self, line: str, input_func: Callable[[str], str] = input,
                output: Callable[[str], None] = print) -> None:
        """Parse and run one command line.

        Args:
            line: Raw command text.
            input_func: Function used for interactive prompts.
            output: Function used to print results.

        Raises:
            ValueError: On invalid arguments (reported to the user).
        """
        parts = line.split()
        name = parts[0].lower()
        name = ALIASES.get(name, name)
        args = parts[1:]
        handler = self._handlers.get(name)
        if handler is None:
            raise ValueError(f"unknown command '{parts[0]}'. Type 'help'.")
        handler(args, input_func, output)

    # ------------------------------------------------------------ handlers
    def _cmd_start(self, args: List[str], input_func, output) -> None:
        """Handle the 'start' command: submit a new order."""
        tokens = list(args)
        if not tokens:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = input_func(prompt).split()
        values = self.parse_coordinates(tokens)
        result = self.order_manager.submit_order(values[0:2], values[2:4])
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]
        output(f"Order #{order.id} created at tick {order.start_time}.")
        output(f"Restaurant grid cell: ({order.restaurant_x}, {order.restaurant_y})")
        output(f"Customer grid cell: ({order.customer_x}, {order.customer_y})")
        if new_rider is not None:
            output(f"New rider added: Rider #{new_rider.rider_id} "
                   f"(cost {self.system.config_value('recruit_cost')}, "
                   f"funds now {self.system.funds})")
        else:
            output("New rider added: no")
        if rider is None:
            output("No rider available (funds insufficient to recruit). "
                   "Order stays pending.")
            return
        output(f"Assigned to Rider #{rider.rider_id}.")
        output(self.display.route_text(rider, order))
        self._time_consumed = False

    def _cmd_status(self, args, input_func, output) -> None:
        """Handle the 'status' command."""
        output(self.display.status_text())

    def _cmd_orders(self, args, input_func, output) -> None:
        """Handle the 'orders' command."""
        output(self.display.orders_text())

    def _cmd_riders(self, args, input_func, output) -> None:
        """Handle the 'riders' command."""
        output(self.display.riders_log_text())

    def _cmd_map(self, args, input_func, output) -> None:
        """Handle the 'map' command."""
        output(self.display.render_map())

    def _cmd_tick(self, args, input_func, output) -> None:
        """Handle the 'tick [n]' command."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= MAX_EXTRA_TICKS:
            raise ValueError(f"tick count must be between 1 and {MAX_EXTRA_TICKS}")
        self.advance(count)
        self._time_consumed = True
        output(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")

    def _cmd_save(self, args, input_func, output) -> None:
        """Handle the 'save [path]' command."""
        path = args[0] if args else "simulation_state.json"
        self.system.save_state(path)
        output(f"State saved to {path}")

    def _cmd_history(self, args, input_func, output) -> None:
        """Handle the 'history' command."""
        if not self.command_history:
            output("No commands yet.")
            return
        for index, cmd in enumerate(self.command_history, start=1):
            output(f"{index:>4}  {cmd}")

    def _cmd_help(self, args, input_func, output) -> None:
        """Handle the 'help' command."""
        output(HELP_TEXT)

    def _cmd_quit(self, args, input_func, output) -> None:
        """Handle the 'quit' and 'exit' commands."""
        self.system.stop()
        output("Goodbye.")
