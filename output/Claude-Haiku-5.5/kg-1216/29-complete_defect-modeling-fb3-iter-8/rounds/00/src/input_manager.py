"""Command parsing, validation and the interactive command loop."""

import logging
from typing import Callable, List, Optional

import grid
from display import DisplayManager, HELP_TEXT
from system import SystemManager

logger = logging.getLogger(__name__)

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
    "e": "exit",
}

MAX_TICKS_PER_COMMAND = 10000


class Command:
    """A parsed user command."""

    def __init__(self, name: str, arguments: List[int]):
        """Store the command name and integer arguments.

        Args:
            name: Canonical command name.
            arguments: Integer arguments.
        """
        self.name = name
        self.arguments = arguments

    def __repr__(self) -> str:
        return f"Command(name={self.name!r}, arguments={self.arguments!r})"


class InputManager:
    """Reads commands from the user and dispatches them to the system."""

    def __init__(self, system: SystemManager, display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print):
        """Create the input manager.

        Args:
            system: The system manager that executes commands.
            display: Display helper used to format output.
            input_func: Function used to read a line of input.
            output_func: Function used to write output.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def _print(self, text: str) -> None:
        """Write text through the output function."""
        self._output(text)

    def parse(self, line: str) -> Command:
        """Parse a raw command line into a ``Command``.

        Args:
            line: Raw text entered by the user.

        Returns:
            The parsed ``Command``.

        Raises:
            ValueError: If the line is empty or an argument is not an integer.
        """
        tokens = line.strip().split()
        if not tokens:
            raise ValueError("empty command")
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        arguments: List[int] = []
        for token in tokens[1:]:
            try:
                arguments.append(int(token))
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
        return Command(name, arguments)

    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._input("> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("Error: no previous command.")
                    continue
                line = self.command_history[-1]
                self._print(f"> {line}")
            if line.lower() == "history":
                for index, item in enumerate(self.command_history, 1):
                    self._print(f"{index:>4}  {item}")
                continue
            self.command_history.append(line)
            try:
                self.execute(line)
            except (EOFError, KeyboardInterrupt):
                break

    def execute(self, line: str) -> bool:
        """Parse and execute one command line.

        Args:
            line: Raw command line.

        Returns:
            True if the command ran successfully, False otherwise.
        """
        try:
            command = self.parse(line)
        except ValueError as exc:
            self._print(f"Error: {exc}. Type 'help' for usage.")
            return False
        handler = self._handlers.get(command.name)
        if handler is None:
            self._print(f"Error: unknown command '{command.name}'. Type 'help'.")
            return False
        try:
            handler(command.arguments)
            return True
        except (ValueError, TypeError) as exc:
            self._print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:  # keep the system alive on unexpected failures
            logger.exception("Unexpected error executing '%s'", line)
            self._print("Error: unexpected internal error; system state preserved.")
        return False

    def _prompt_coordinates(self) -> List[int]:
        """Interactively prompt for the four order coordinates.

        Returns:
            List of four raw integers.
        """
        labels = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]
        values: List[int] = []
        for label in labels:
            while True:
                raw = self._input(f"{label} (0-800): ").strip()
                try:
                    values.append(int(raw))
                    break
                except ValueError:
                    self._print(f"Error: '{raw}' is not an integer. Try again.")
        return values

    def _cmd_start(self, args: List[int]) -> None:
        """Handle ``start``: create and dispatch an order."""
        if not args:
            coords = self._prompt_coordinates()
        elif len(args) == 4:
            coords = args
        else:
            raise ValueError("start needs exactly 4 integers: "
                             "restaurant_x restaurant_y customer_x customer_y")
        rx, ry, cx, cy = [grid.validate_coordinate(v) for v in coords]
        result = self.system.submit_order((rx, ry), (cx, cy))
        self._print(self.display.format_order_result(result))

    def _cmd_status(self, args: List[int]) -> None:
        """Handle ``status``: show system snapshot."""
        self._print(self.display.format_status())

    def _cmd_orders(self, args: List[int]) -> None:
        """Handle ``orders``: list all orders."""
        self._print(self.display.format_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[int]) -> None:
        """Handle ``riders``: show the status-change log."""
        self._print(self.display.format_riders())

    def _cmd_map(self, args: List[int]) -> None:
        """Handle ``map``: show the ASCII map."""
        self._print(self.display.render_map())

    def _cmd_tick(self, args: List[int]) -> None:
        """Handle ``tick [n]``: advance the simulation."""
        count = args[0] if args else 1
        if len(args) > 1:
            raise ValueError("tick takes at most one argument")
        if count < 1 or count > MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        self.system.tick(count)
        self._print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")

    def _cmd_help(self, args: List[int]) -> None:
        """Handle ``help``: show usage."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: List[int]) -> None:
        """Handle ``quit``/``exit``: stop the main loop."""
        self.system.running = False
        self._print("Goodbye.")
