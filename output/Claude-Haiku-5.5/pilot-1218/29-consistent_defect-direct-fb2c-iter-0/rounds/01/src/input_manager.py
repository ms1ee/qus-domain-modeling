"""Command-line parsing, validation and the interactive main loop.

Each loop iteration reads one command, executes it, and then advances the
simulation by one tick.
"""

import logging
from typing import Callable, Dict, List, Optional, Tuple

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order from restaurant to customer (0-1000)
  status               (st) Show funds and every rider's state
  orders               (o)  Show all orders
  riders               (r)  Show every rider's status-change log
  map                  (m)  Show the ASCII map
  tick [n]             (t)  Advance the clock by n ticks (default 1)
  save [path]          (sv) Save state to JSON (default dispatch_state.json)
  history              (hist) Show command history
  !!  / !n                  Repeat the last command / command number n
  help                 (h, ?) Show this help
  quit | exit          (q, x) Leave the simulator
Each loop iteration also advances the simulation by one tick."""


class InputManager:
    """Parse, validate and dispatch user commands.

    Attributes:
        system: The SystemManager that owns the simulation.
        display: The DisplayManager used for output.
        history: Executed command lines.
    """

    ALIASES = {
        "s": "start", "st": "status", "o": "orders", "r": "riders",
        "m": "map", "t": "tick", "h": "help", "?": "help",
        "hist": "history", "sv": "save", "q": "quit", "x": "exit",
    }

    def __init__(self, system: SystemManager, display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the input manager.

        Args:
            system: Simulation manager.
            display: Display manager.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print output.
        """
        self.system = system
        self.display = display
        self.planner = PathPlanner()
        self.history: List[str] = []
        self._input = input_func
        self._print = output_func
        self._commands: Dict[str, Callable[[List[str]], None]] = {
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

    def _prompt(self) -> str:
        """Return the prompt string including the current tick."""
        return f"[t={self.system.time}] > "

    def resolve(self, line: str) -> str:
        """Expand history references and return the command text.

        Args:
            line: Raw input line.

        Returns:
            Command text with history references expanded.

        Raises:
            ValueError: If a history reference is invalid.
        """
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("No previous command to repeat.")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"No history entry numbered {index}.")
            return self.history[index - 1]
        return text

    def parse_command(self, text: str) -> Tuple[str, List[str]]:
        """Split command text into a canonical name and its arguments.

        Args:
            text: Command text.

        Returns:
            Tuple (command_name, argument_list).
        """
        parts = text.split()
        name = parts[0].lower()
        return self.ALIASES.get(name, name), parts[1:]

    def parse_coordinates(self, tokens: List[str]) -> List[int]:
        """Validate four coordinate tokens.

        Args:
            tokens: Raw tokens.

        Returns:
            Validated integers.

        Raises:
            ValueError: On format or range errors.
        """
        return OrderManager.validate_coordinates(tokens)

    def handle_command(self, line: str) -> None:
        """Execute one command line.

        Args:
            line: Raw input line.

        Raises:
            ValueError: For unknown commands and invalid arguments.
        """
        text = self.resolve(line)
        if not text:
            return
        self.history.append(text)
        name, args = self.parse_command(text)
        handler = self._commands.get(name)
        if handler is None:
            raise ValueError(
                f"Unknown command '{name}'. Type 'help' for the command list.")
        handler(args)

    def run(self) -> None:
        """Run the interactive loop until the system stops.

        Each iteration reads one command, executes it, and then advances the
        simulation by one tick. Errors are reported and the loop continues.
        """
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._input(self._prompt())
                self.handle_command(line)
            except ValueError as exc:
                self._print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                self.system.stop()
                break
            except Exception:  # noqa: BLE001
                logger.exception("Unexpected error while handling command")
                self._print("Unexpected internal error (see log). "
                            "System state preserved.")
            if self.system.running:
                self._safe_tick()
        self._print("Simulator stopped.")

    def _safe_tick(self) -> None:
        """Advance one tick and recover from unexpected errors."""
        try:
            self.system.tick()
        except Exception:  # noqa: BLE001
            logger.exception("Tick failed")
            self._print("Internal tick error (see log); continuing.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates."""
        if not args:
            args = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.parse_coordinates(args)
        result = self.system.submit_order(coords)
        order = result["order"]
        rider = result["rider"]
        route = None
        if rider is not None:
            route = self.planner.plan_route(
                rider.position, [order.res_pos, order.cus_pos])
        self._print(self.display.render_order_result(
            order, rider, bool(result["new_riders"]), route,
            self.system.riders))

    def _cmd_status(self, args: List[str]) -> None:
        """Show funds and rider states."""
        self._print(self.display.render_status(
            self.system.funds, self.system.riders, self.system.time,
            len(self.system.order_manager.pending_orders())))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show every order."""
        self._print(self.display.render_orders(
            self.system.order_manager.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show every rider's status-change log."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self._print(self.display.render_map(
            self.system.riders, self.system.order_manager.all_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the clock by n ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count.")
        if not 1 <= count <= 1000:
            raise ValueError("Tick count must be between 1 and 1000.")
        for _ in range(count):
            self._safe_tick()
        self._print(f"Advanced {count} tick(s). Current tick: "
                    f"{self.system.time}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Save state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"Could not save to {path}: {exc}")
        self._print(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Show command history."""
        if not self.history:
            self._print("No command history.")
            return
        for index, entry in enumerate(self.history, start=1):
            self._print(f"  {index:>3}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the command list."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the simulator."""
        self.system.stop()
        self._print("Goodbye.")
