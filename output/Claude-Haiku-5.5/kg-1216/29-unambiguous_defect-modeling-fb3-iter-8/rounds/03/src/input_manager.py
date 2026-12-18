"""Command parsing, validation and dispatch for the command-line interface.

Supported commands (aliases in parentheses):
    start (s)       Enter restaurant and customer coordinates and assign.
    status (st)     Show funds, riders and consistency check.
    orders (o)      Show all orders.
    riders (r)      Show every rider's status change log.
    map (m)         Show the ASCII map.
    tick (t) [n]    Advance the simulation by n ticks (default 1).
    save [file]     Save the state to a JSON file.
    history         Show previously entered commands.
    !!              Repeat the previous command.
    help (h, ?)     Show the command list.
    quit (q)/exit (x)  Leave the program.
"""

import logging
import math
from typing import Callable, Dict, List, Optional, Tuple

from display import DisplayManager
from order import find_best_rider_for_order
from path_planner import MAP_SIZE, PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

PROMPT = "dispatch> "
DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 10000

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
    "hist": "history",
}

HELP_TEXT = """Commands:
  start (s)            Enter: restaurant_x restaurant_y customer_x customer_y
                       (integers 0-800). Assigns the best rider.
  status (st)          Funds, riders, positions, states and consistency.
  orders (o)           Details of all orders.
  riders (r)           Status change log of every rider.
  map (m)              ASCII map of riders and orders.
  tick (t) [n]         Advance the simulation by n ticks (default 1).
  save [file]          Save the system state to JSON.
  history              List previously entered commands.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program."""


class InputManager:
    """Parses user input and routes it to command handlers.

    Attributes:
        system: The SystemManager that owns the simulation state.
        display: DisplayManager used to render output.
        command_history: Commands entered so far, in order.
    """

    def __init__(self, system: SystemManager, display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            system: Simulation state owner.
            display: Renderer for all textual output.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to write output lines.
        """
        self.system = system
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.command_history: List[str] = []
        self._planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], str]] = {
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

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and arguments.

        Args:
            line: Raw user input.

        Returns:
            Tuple ``(command, args)``. The command is empty for blank input.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        return COMMAND_ALIASES.get(name, name), tokens[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Four strings, each representing an integer 0-800.

        Returns:
            List of four integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def execute(self, line: str) -> Optional[str]:
        """Execute one line of user input and return the response text.

        Args:
            line: Raw input line.

        Returns:
            Text to display, or None for blank input.

        Raises:
            EOFError: Propagated when input is closed.
            KeyboardInterrupt: Propagated when the user interrupts.
        """
        stripped = line.strip()
        if not stripped:
            return None
        if stripped == "!!":
            if not self.command_history:
                return "No previous command to repeat."
            stripped = self.command_history[-1]

        self.command_history.append(stripped)
        command, args = self.parse_command(stripped)
        handler = self._handlers.get(command)
        if handler is None:
            return (f"Unknown command '{command}'. "
                    "Type 'help' for the list of commands.")
        try:
            return handler(args)
        except (EOFError, KeyboardInterrupt):
            raise
        except ValueError as exc:
            return f"Input error: {exc}"
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            logger.exception("Unexpected failure in command '%s'", command)
            return (f"Internal error while running '{command}': {exc}. "
                    "The simulation state was preserved.")

    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        self.output_func("Food Delivery Dispatch Simulator. "
                         "Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self.output_func("")
                break
            message = self.execute(line)
            if message:
                self.output_func(message)

    def _prompt_coordinates(self) -> List[str]:
        """Ask the user for the four order coordinates.

        Returns:
            Raw tokens entered by the user.
        """
        self.output_func("Enter restaurant_x restaurant_y customer_x "
                         "customer_y (integers 0-800):")
        return self.input_func("coords> ").replace(",", " ").split()

    def _cmd_start(self, args: List[str]) -> str:
        """Create an order, recruit if needed, and assign the best rider.

        Args:
            args: Optional four coordinate tokens. Prompts when omitted.

        Returns:
            Assignment report with route map.
        """
        tokens = args if args else self._prompt_coordinates()
        values = self.parse_coordinates(tokens)
        manager = self.system.order_manager

        order = manager.create_order(values[:2], values[2:])
        new_rider = False
        if not self.system.has_idle_rider():
            if self.system.add_rider() is not None:
                new_rider = True

        rider = find_best_rider_for_order(order)
        if rider is None:
            manager.cancel_order(order)
            return ("No rider is available and funds are insufficient to "
                    "recruit one. Order cancelled.")

        manager.assign_order(order, rider)
        route = self._planned_route(rider, order)
        estimated = max(1, math.ceil(
            PathPlanner.path_length(route) / rider.speed))
        return self.display.render_assignment(
            order, rider, new_rider, route, estimated, self.system.funds)

    def _planned_route(self, rider, order) -> List[Tuple[int, int]]:
        """Plan the estimated route: rider to restaurant to customer.

        Args:
            rider: Assigned rider.
            order: Assigned order.

        Returns:
            Ordered list of intersections.
        """
        to_restaurant = self._planner.plan(rider.position, order.res_pos)
        to_customer = self._planner.plan(order.res_pos, order.cus_pos)
        return to_restaurant + to_customer[1:]

    def _cmd_status(self, args: List[str]) -> str:
        """Show the system status snapshot.

        Args:
            args: Ignored.

        Returns:
            Status report.
        """
        return self.display.render_status(self.system)

    def _cmd_orders(self, args: List[str]) -> str:
        """Show details for all orders.

        Args:
            args: Ignored.

        Returns:
            Order table.
        """
        return self.display.render_orders(self.system.order_manager.orders)

    def _cmd_riders(self, args: List[str]) -> str:
        """Show the status change log of every rider.

        Args:
            args: Ignored.

        Returns:
            Rider log report.
        """
        return self.display.render_rider_logs(self.system.riders)

    def _cmd_map(self, args: List[str]) -> str:
        """Show the ASCII map with riders and active orders.

        Args:
            args: Ignored.

        Returns:
            Map text.
        """
        return self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders())

    def _cmd_tick(self, args: List[str]) -> str:
        """Advance the simulation.

        Args:
            args: Optional number of ticks.

        Returns:
            Summary of the simulation after advancing.

        Raises:
            ValueError: If the tick count is not a valid positive integer.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
                raise ValueError(
                    f"tick count must be between 1 and "
                    f"{MAX_TICKS_PER_COMMAND}")
        self.system.tick(steps)
        completed = len(self.system.order_manager.completed_orders())
        return (f"Advanced {steps} tick(s). Current tick: "
                f"{self.system.current_tick}. Active orders: "
                f"{self.system.active_order_count()}. Completed orders: "
                f"{completed}.")

    def _cmd_save(self, args: List[str]) -> str:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.

        Returns:
            Confirmation or error message.
        """
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save(path)
        except OSError as exc:
            return f"Could not save state to {path}: {exc}"
        return f"System state saved to {path}."

    def _cmd_history(self, args: List[str]) -> str:
        """List previously entered commands.

        Args:
            args: Ignored.

        Returns:
            Numbered command history.
        """
        if not self.command_history:
            return "No commands entered yet."
        return "\n".join(f"{index:>4}  {command}" for index, command
                         in enumerate(self.command_history, start=1))

    def _cmd_help(self, args: List[str]) -> str:
        """Show the command list.

        Args:
            args: Ignored.

        Returns:
            Help text.
        """
        return HELP_TEXT

    def _cmd_quit(self, args: List[str]) -> str:
        """Stop the main loop.

        Args:
            args: Ignored.

        Returns:
            Farewell message.
        """
        self.system.stop()
        return "Goodbye."
