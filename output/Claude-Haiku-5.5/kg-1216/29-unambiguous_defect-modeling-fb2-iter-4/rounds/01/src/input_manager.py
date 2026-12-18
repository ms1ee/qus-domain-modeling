"""Command-line input parsing, command dispatch and command history."""

import logging
from typing import Callable, List, Optional, Sequence

import globalvar
import system
from display import DisplayManager
from order import validate_coordinates

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Place an order: restaurant then customer coordinates (0-800).
                           Prompts for the four numbers if none are given.
  status [st]              Show system funds, riders, their status and order lists.
  orders [o]               Show details of all orders.
  riders [r]               Show every recorded rider status change.
  map [m]                  Show the ASCII map with riders and active orders.
  tick [t] [n]            Advance the simulation by n ticks (default 1).
  save [path]              Save state to a JSON file.
  history                  Show command history.
  !!                       Repeat the previous command.
  help [h, ?]              Show this help.
  quit [q] / exit          Exit the program."""

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "save": "save",
    "history": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "q": "quit", "exit": "quit",
}


class InputManager:
    """Reads commands, validates input and invokes the matching action.

    Attributes:
        command_history: Ordered list of executed command lines.
    """

    def __init__(self, display: Optional[DisplayManager] = None,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[..., None]] = None) -> None:
        """Create the input manager.

        Args:
            display: Renderer to use (a new DisplayManager by default).
            input_func: Function used to read a line (defaults to ``input``).
            output_func: Function used to print output (defaults to ``print``).
        """
        self.command_history: List[str] = []
        self.display = display or DisplayManager()
        self._input = input_func or input
        self._output = output_func or print

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Text tokens, expected to be four integers.

        Returns:
            The validated coordinates.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                value is out of range.
        """
        if len(tokens) != 4:
            raise ValueError("Expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                values.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
        return validate_coordinates(values)

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        self._output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while system.is_running():
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._output("")
                system.stop()
                break
            try:
                self.handle_line(line)
            except Exception as exc:  # graceful recovery: report and continue
                logger.exception("Command failed: %r", line)
                self._output(f"Error: {exc}")

    def handle_line(self, line: str) -> None:
        """Parse and execute a single command line.

        Args:
            line: Raw user input.
        """
        text = line.strip()
        if not text:
            return
        if text == "!!":
            if not self.command_history:
                self._output("No previous command to repeat.")
                return
            text = self.command_history[-1]
            self._output(f"Repeating: {text}")
        tokens = text.split()
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            self._output(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        self.command_history.append(text)
        handler = getattr(self, f"_cmd_{command}")
        handler(tokens[1:])

    def _cmd_start(self, args: List[str]) -> None:
        """Handle order placement."""
        if not args:
            self._output("Enter restaurant_x restaurant_y customer_x customer_y (0-800):")
            args = self._input("start> ").split()
        coords = self.parse_coordinates(args)
        result = system.dispatch_order(coords)
        rx, ry = result["restaurant"]
        cx, cy = result["customer"]
        route = result["route"]
        self._output(f"Order #{result['order_id']} accepted.")
        self._output(f"  Restaurant (grid): ({rx}, {ry})")
        self._output(f"  Customer   (grid): ({cx}, {cy})")
        self._output(f"  New rider recruited: {'yes' if result['new_rider'] else 'no'}")
        self._output(f"  Assigned rider: #{result['rider_id']} at "
                     f"{result['rider_position']}, speed {result['speed']} units/tick")
        self._output(f"  Delivery distance: {result['distance']:.0f} units; "
                     f"estimated time: {result['estimated_time']} ticks")
        self._output("  Route map:")
        self._output(self.display.render_map(route=route))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self._output(self.display.render_status())

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all order details."""
        self._output(self.display.render_orders())

    def _cmd_riders(self, args: List[str]) -> None:
        """Show all rider status-change records."""
        self._output(self.display.render_rider_logs())

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._output(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulated clock."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("Tick count must be between 1 and 1000.")
        final_tick = system.advance(count)
        self._output(f"Advanced {count} tick(s). Current tick: {final_tick}. "
                     f"Funds: {system.get_funds()}")
        issues = system.check_consistency()
        for issue in issues:
            self._output(f"Warning: {issue}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to JSON."""
        path = args[0] if args else "dispatch_state.json"
        written = system.save_state(path)
        self._output(f"State saved to {written}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._output("No commands yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._output(f"  {index:>3}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print help text."""
        self._output(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the program."""
        system.stop()
        self._output("Goodbye.")
