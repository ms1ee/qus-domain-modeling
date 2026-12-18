"""Command parsing, input validation and the interactive command loop."""

import logging
import math

from config import DEFAULT_CONFIG, STATE_FILE
from display import DisplayManager
from order_model import Order
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.input")

MAX_COORDINATE = DEFAULT_CONFIG["max_coordinate"]
MAX_TICKS_PER_COMMAND = 10000

COMMAND_ALIASES = {
    "start": "start", "a": "start",
    "status": "status", "s": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands:
  start  (a)  [rx ry cx cy]  Dispatch an order. Coordinates 0-1000.
                             Prompts for them if omitted.
  status (s)                 Show funds, riders and their orders.
  orders (o)                 Show all orders.
  riders (r)                 Show every rider's status-change log.
  map    (m)                 Show the ASCII map with riders and orders.
  tick   (t)  [n]            Advance simulated time by n ticks (default 1).
  save        [file]         Save state as JSON (default dispatch_state.json).
  history     (hist)         Show command history.
  !!                         Repeat the previous command.
  help   (?)                 Show this help.
  quit   (q)  / exit         Exit the program."""


class InputManager:
    """Reads commands, validates arguments and invokes handlers.

    Attributes:
        system: SystemManager instance.
        display: DisplayManager instance.
        command_history: List of accepted command lines.
    """

    def __init__(self, system, display=None, input_func=None,
                 output_func=None):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: Optional DisplayManager; a default one is created if None.
            input_func: Callable used to read lines (defaults to input).
            output_func: Callable used to write lines (defaults to print).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.command_history = []
        self._input = input_func or input
        self._output = output_func or print

    def _print(self, text=""):
        """Write text through the configured output function."""
        self._output(text)

    def _remember(self, line):
        """Store a command line in history, respecting the history limit."""
        self.command_history.append(line)
        limit = int(DEFAULT_CONFIG["history_limit"])
        if len(self.command_history) > limit:
            del self.command_history[:len(self.command_history) - limit]

    def run(self):
        """Run the interactive command loop until quit or end of input.

        Each accepted command is one iteration of the main loop; simulated
        time advances through the ``tick`` command.

        Returns:
            None
        """
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print()
                self.system.shutdown()
                break
            line = (line or "").strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("No previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self._print(f"Repeating: {line}")
            self._remember(line)
            try:
                self.execute(line)
            except Exception as exc:  # keep the simulator alive on errors
                LOGGER.exception("command failed: %s", line)
                self._print(f"Error: {exc}. The system state was preserved.")
                try:
                    self.system.recover()
                except Exception:
                    LOGGER.exception("state recovery failed")

    def execute(self, line):
        """Parse and execute one command line.

        Args:
            line: Raw command text.

        Returns:
            None
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help'.")
            return
        handler = getattr(self, f"_cmd_{name}")
        handler(tokens[1:])

    def parse_coordinates(self, tokens):
        """Validate four integer coordinates.

        Args:
            tokens: List of string tokens.

        Returns:
            list[int]: The four validated coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers, got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAX_COORDINATE:
                raise ValueError(f"coordinate {value} is outside 0-"
                                 f"{MAX_COORDINATE}")
            values.append(value)
        return values

    def _cmd_start(self, args):
        """Handle ``start``: dispatch a new order.

        Args:
            args: Optional four coordinate tokens.

        Returns:
            None
        """
        if not args:
            self._print("Enter restaurant_x restaurant_y customer_x "
                        "customer_y (empty line to cancel):")
            entered = (self._input("order> ") or "").strip()
            if not entered:
                self._print("Order cancelled.")
                return
            args = entered.replace(",", " ").split()
        try:
            coords = self.parse_coordinates(args)
        except ValueError as exc:
            self._print(f"Invalid input: {exc}. Expected: "
                        "restaurant_x restaurant_y customer_x customer_y")
            return
        order = Order((coords[0], coords[1]), (coords[2], coords[3]))
        rider, new_rider = self.system.dispatch_order(order)
        if rider is None:
            self._print(f"Order #{order.id} is pending: no rider is available "
                        f"and funds are {self.system.funds}.")
            return
        route = self.system.path_planner.plan_route(
            [rider.position(), order.restaurant_pos, order.customer_pos])
        self._print(self.display.render_start_summary(
            order, rider, new_rider, route, self.system.funds))

    def _cmd_status(self, args):
        """Handle ``status``: show a snapshot of the system.

        Args:
            args: Ignored.

        Returns:
            None
        """
        issues = self.system.recover()
        if issues:
            self._print("Recovered inconsistent state:")
            for issue in issues:
                self._print(f"  - {issue}")
        self._print(self.display.render_status(self.system))

    def _cmd_orders(self, args):
        """Handle ``orders``: list all orders.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args):
        """Handle ``riders``: show every rider's status-change log.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._print(self.display.render_riders_log(self.system.riders))

    def _cmd_map(self, args):
        """Handle ``map``: draw the ASCII city map.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._print(self.display.render_map(self.system.riders,
                                            self.system.order_manager.orders))

    def _cmd_tick(self, args):
        """Handle ``tick``: advance simulated time.

        Args:
            args: Optional number of ticks.

        Returns:
            None
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self._print(f"'{args[0]}' is not an integer.")
                return
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                self._print(f"Tick count must be between 1 and "
                            f"{MAX_TICKS_PER_COMMAND}.")
                return
        self.system.run_ticks(count)
        busy = sum(1 for r in self.system.riders if r.active_orders())
        self._print(f"Advanced {count} tick(s). Time is now "
                    f"{self.system.current_time}; busy riders: {busy}.")

    def _cmd_save(self, args):
        """Handle ``save``: write the system state to a JSON file.

        Args:
            args: Optional output path.

        Returns:
            None
        """
        path = args[0] if args else STATE_FILE
        try:
            written = self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save state: {exc}")
            return
        self._print(f"State saved to {written}.")

    def _cmd_history(self, args):
        """Handle ``history``: print previously entered commands.

        Args:
            args: Ignored.

        Returns:
            None
        """
        if not self.command_history:
            self._print("No commands in history.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self._print(f"  {index:>3}  {line}")

    def _cmd_help(self, args):
        """Handle ``help``: print the command reference.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Handle ``quit``/``exit``: stop the main loop.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self.system.shutdown()
        self._print("Goodbye.")
