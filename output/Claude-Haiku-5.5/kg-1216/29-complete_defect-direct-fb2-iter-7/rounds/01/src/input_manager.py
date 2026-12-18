"""Command parsing, input validation and command dispatch for the CLI."""

import logging
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch.input")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Enter an order (restaurant then customer, 0-800 each)
  status  (s)          System funds, riders and their states/orders
  orders  (o)          Details of all orders
  riders  (r)          Status-change log of every rider
  map     (m)          8x8 cell map and street map
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  history (hist)       List executed commands
  !!  /  !n           Repeat the last command / the n-th command in history
  save [file] (sv)     Save parameters, riders and orders as JSON
  help  (h, ?)         Show this help
  quit  / exit (q, x)  Leave the program"""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers."""

    ALIASES: Dict[str, str] = {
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
        "sv": "save",
        "hist": "history",
    }

    def __init__(self, system: SystemManager, order_manager: OrderManager,
                 display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            system: System manager used for ticks, funds and riders.
            order_manager: Handles order submission.
            display: Produces text output.
            input_func: Function used for interactive prompts.
            output_func: Function used for output.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.history: List[str] = []
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _out(self, text: str) -> None:
        """Print text through the configured output function."""
        self.output_func(text)

    @staticmethod
    def split_numbers(text: str) -> List[str]:
        """Split text into tokens, accepting spaces, commas and brackets."""
        return [token for token in re.split(r"[\s,\[\]]+", text.strip()) if token]

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Textual tokens, expected to be
                ``restaurant_x restaurant_y customer_x customer_y``.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range of a value is wrong.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y "
                f"(got {len(tokens)})"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= PathPlanner.MAP_SIZE:
                raise ValueError(
                    f"coordinate {value} out of range 0-{PathPlanner.MAP_SIZE}"
                )
            values.append(value)
        return values

    def handle_line(self, line: str) -> bool:
        """Process one line of user input.

        Args:
            line: Raw text entered by the user.

        Returns:
            True while the program should keep running, else False.
        """
        text = line.strip()
        if not text:
            return self.system.is_running()
        if text.startswith("!"):
            text = self._resolve_history(text)
            if text is None:
                return self.system.is_running()
        self.history.append(text)
        parts = text.split()
        command = self.ALIASES.get(parts[0].lower(), parts[0].lower())
        handler = self.handlers.get(command)
        if handler is None:
            self._out(f"Unknown command '{parts[0]}'. Type 'help' for the command list.")
            return self.system.is_running()
        try:
            handler(parts[1:])
        except ValueError as exc:
            self._out(f"Input error: {exc}")
        except Exception:  # noqa: BLE001 - never crash the interactive loop
            logger.exception("Unexpected error while running '%s'", command)
            self._out("Unexpected internal error; the system state was preserved.")
        return self.system.is_running()

    def _resolve_history(self, text: str) -> Optional[str]:
        """Expand '!!' or '!n' into a command from history."""
        if text == "!!":
            if not self.history:
                self._out("No previous command.")
                return None
            return self.history[-1]
        if text[1:].isdigit():
            index = int(text[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            self._out(f"History entry {index} does not exist.")
            return None
        self._out(f"Unknown history reference '{text}'.")
        return None

    # ----- handlers ----------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Enter an order, prompting for coordinates if none are given."""
        tokens = self.split_numbers(" ".join(args))
        if not tokens:
            prompt = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            tokens = self.split_numbers(prompt)
        values = self.parse_coordinates(tokens)
        result = self.order_manager.submit(values)
        self._out(self.display.format_order_result(result))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        riders = self.system.riders()
        orders = self.order_manager.all_orders()
        self._out(self.display.format_status(
            self.system.get_tick(), self.system.get_funds(), riders, orders))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        self._out(self.display.format_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log for all riders."""
        self._out(self.display.format_rider_logs(self.system.riders()))

    def cmd_map(self, args: List[str]) -> None:
        """Show the cell map and the street map."""
        riders = self.system.riders()
        orders = self.order_manager.all_orders()
        self._out(self.display.render_grid(riders, orders))
        self._out("")
        self._out("Street map:")
        self._out(self.display.render_street_map(riders, orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` ticks, one loop iteration per tick."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        self._out(f"Advanced {count} tick(s); current time is tick {self.system.get_tick()}.")

    def cmd_history(self, args: List[str]) -> None:
        """List executed commands with their numbers."""
        if not self.history:
            self._out("History is empty.")
            return
        for number, entry in enumerate(self.history, start=1):
            self._out(f"{number:>4}  {entry}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file."""
        path = self.system.save_state(args[0] if args else None)
        self._out(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help text."""
        self._out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self._out("Shutting down dispatch system.")
