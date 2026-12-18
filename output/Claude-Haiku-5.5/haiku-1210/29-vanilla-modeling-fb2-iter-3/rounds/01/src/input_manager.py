"""Command parsing, validation and the interactive command loop."""

import logging
import re
from typing import Callable, Dict, List, Optional

import config
from display import DisplayManager
from order_model import Order

logger = logging.getLogger(__name__)

COMMAND_ALIASES: Dict[str, str] = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (s)     Create an order; prompts if coordinates are omitted
  status               (st)    Funds, riders, their state and orders
  orders               (o)     Details of every order
  riders               (r)     Event log of every rider
  map                  (m)     ASCII map of riders and active orders
  tick [n]             (t)     Advance the simulation by n ticks (default 1)
  history              (hist)  Show recent commands
  !!                           Repeat the previous command
  help                 (h)     Show this help
  quit / exit          (q)     Leave the simulator
Coordinates are integers 0-800; separate values with spaces or commas."""


def split_tokens(text: str) -> List[str]:
    """Split user text on whitespace and commas, dropping empty tokens."""
    return [token for token in re.split(r"[\s,]+", text.strip()) if token]


def parse_coordinates(tokens: List[str]) -> List[int]:
    """Validate four coordinate tokens.

    Args:
        tokens: Raw string tokens.

    Returns:
        ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Raises:
        ValueError: On wrong count, non-integer text or out-of-range values.
    """
    if len(tokens) != 4:
        raise ValueError(
            "expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
    values: List[int] = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(
                f"coordinate {value} is out of range 0-{config.MAP_SIZE}")
        values.append(value)
    return values


def _grid_cell(value: int) -> int:
    """Return the grid cell index (0-7) containing a coordinate."""
    return min(value // config.CELL_SIZE, config.GRID_SIZE - 1)


class InputManager:
    """Parses user commands and runs the interactive loop.

    Attributes:
        manager: The SystemManager being controlled.
        display: DisplayManager used for output.
        command_history: Every command entered, in order.
    """

    def __init__(self, manager, display: Optional[DisplayManager] = None,
                 input_func: Callable[[str], str] = input) -> None:
        """Create the input manager.

        Args:
            manager: Active SystemManager.
            display: Optional DisplayManager (created if omitted).
            input_func: Function used to read lines (replaceable for tests).
        """
        self.manager = manager
        self.display = display or DisplayManager()
        self.command_history: List[str] = []
        self._input = input_func

    def run(self) -> None:
        """Run the main loop until the system stops or input ends."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.manager.running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            output = self.execute(line)
            if output:
                print(output)
            self.manager.repair() if self.manager.check_consistency() else None

    def execute(self, line: str) -> Optional[str]:
        """Execute one command line and return its output text.

        Args:
            line: Raw user input.

        Returns:
            Output text, or None for an empty line.
        """
        text = line.strip()
        if not text:
            return None
        if text == "!!":
            if not self.command_history:
                return "Error: no previous command to repeat."
            text = self.command_history[-1]
        self.command_history.append(text)

        tokens = split_tokens(text)
        name = COMMAND_ALIASES.get(tokens[0].lower())
        if name is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
        handler: Callable[[List[str]], str] = getattr(self, f"_cmd_{name}")
        try:
            return handler(tokens[1:])
        except ValueError as exc:
            return f"Error: {exc}"
        except Exception:  # pragma: no cover - defensive recovery path
            logger.exception("Unexpected error while running '%s'", text)
            repairs = self.manager.repair()
            detail = "; ".join(repairs) if repairs else "no repairs needed"
            return f"Unexpected internal error; state checked ({detail}). See log."

    # ----- command handlers -------------------------------------------------
    def _cmd_start(self, args: List[str]) -> str:
        """Create an order from four coordinates and dispatch it."""
        if not args:
            try:
                raw = self._input("Enter restaurant_x restaurant_y customer_x customer_y: ")
            except (EOFError, KeyboardInterrupt):
                raise ValueError("no coordinates provided") from None
            args = split_tokens(raw)
        values = parse_coordinates(args)
        result = self.manager.accept_order(*values)
        order: Order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]
        rx, ry, cx, cy = values
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"Restaurant: input ({rx},{ry}) -> grid cell ({_grid_cell(rx)},{_grid_cell(ry)}), "
            f"center {order.res_pos}",
            f"Customer:   input ({cx},{cy}) -> grid cell ({_grid_cell(cx)},{_grid_cell(cy)}), "
            f"center {order.cus_pos}",
            (f"New rider added: yes (R{new_rider.rider_id})" if new_rider is not None
             else "New rider added: no"),
        ]
        if rider is None:
            lines.append(f"No rider available; order #{order.id} stays pending "
                         f"(funds: {self.manager.funds}).")
        else:
            lines.append(self.display.render_route(order, rider, result["route"]))
        return "\n".join(lines)

    def _cmd_status(self, args: List[str]) -> str:
        """Show funds, riders and their orders plus consistency info."""
        text = self.display.render_status(self.manager)
        issues = self.manager.check_consistency()
        if issues:
            text += "\nConsistency issues: " + "; ".join(issues)
        else:
            text += "\nConsistency: OK"
        return text

    def _cmd_orders(self, args: List[str]) -> str:
        """Show details of every order."""
        return self.display.render_orders(self.manager.order_manager.all_orders)

    def _cmd_riders(self, args: List[str]) -> str:
        """Show the status-change log of every rider."""
        return self.display.render_rider_history(self.manager.riders)

    def _cmd_map(self, args: List[str]) -> str:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.manager.order_manager.all_orders
                  if o.status != Order.STATUS_COMPLETED]
        return self.display.render_map(self.manager.riders, active)

    def _cmd_tick(self, args: List[str]) -> str:
        """Advance the simulation by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        self.manager.run_ticks(count)
        return f"Advanced {count} tick(s); simulated time is now {self.manager.simulated_time}."

    def _cmd_history(self, args: List[str]) -> str:
        """List the most recent commands."""
        if not self.command_history:
            return "No commands yet."
        recent = self.command_history[-20:]
        start_index = len(self.command_history) - len(recent) + 1
        return "\n".join(f"{i:>4}  {cmd}"
                         for i, cmd in enumerate(recent, start=start_index))

    def _cmd_help(self, args: List[str]) -> str:
        """Show the command list."""
        return HELP_TEXT

    def _cmd_quit(self, args: List[str]) -> str:
        """Stop the main loop."""
        self.manager.running = False
        return "Shutting down. Goodbye."
