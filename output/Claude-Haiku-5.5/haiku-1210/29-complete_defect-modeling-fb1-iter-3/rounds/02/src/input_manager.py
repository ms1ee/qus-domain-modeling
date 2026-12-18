"""Command parsing, validation, and the interactive command loop."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

import config
from display import DisplayManager
from path_planner import is_valid_coordinate
from system import SystemManager

try:  # Optional line-editing and history support on Unix-like systems.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    readline = None

logger = logging.getLogger(__name__)

WELCOME = (
    "Food Delivery Dispatch Simulator. Type 'help' for commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x/y, customer x/y, 0-800).
                       Runs the simulation until the order is delivered.
  status | s           Show funds, riders and the map.
  orders | o           Show all orders.
  riders | r           Show every rider status change.
  map | m              Show the map with riders and open orders.
  wait [n] | w [n]     Advance the simulation by n ticks (default 1).
  remove <rider_id>    Remove an idle rider with no orders.
  save [file]          Save system state as JSON.
  history              Show command history.
  !! / !n              Repeat last / n-th command.
  help | h | ?         Show this help.
  quit | exit | q | x  Exit the program.
"""

ALIASES = {
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "w": "wait",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Parses user commands and dispatches them to the system.

    Note: the simulation clock advances once per simulated tick, which
    happens through ``start`` (run to completion) and ``wait``.
    """

    prompt = "dispatch> "

    def __init__(
        self,
        system: SystemManager,
        display: Optional[DisplayManager] = None,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: The system to control.
            display: Display helper; created if omitted.
            input_func: Function used to read lines (injectable).
            output_func: Function used to print output (injectable).
        """
        self.system = system
        self.display = display or DisplayManager()
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "remove": self.cmd_remove,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }

    def out(self, text: str = "") -> None:
        """Print a line through the output function."""
        self._output(text)

    @staticmethod
    def parse_coordinates(tokens: Sequence[str]) -> List[int]:
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Raw string tokens.

        Returns:
            The four coordinates as integers.

        Raises:
            ValueError: With a user-facing message on invalid input.
        """
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 coordinates: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not is_valid_coordinate(value):
                raise ValueError(f"Coordinate {value} is out of range 0-800")
            values.append(value)
        return values

    @staticmethod
    def tokenize(text: str) -> List[str]:
        """Split a command line into tokens (commas count as spaces)."""
        return text.replace(",", " ").split()

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self.out(WELCOME)
        try:
            while self.system.running:
                try:
                    line = self._input(self.prompt)
                except EOFError:
                    self.out("\nEnd of input. Exiting.")
                    break
                if not self.handle_command(line):
                    break
        except KeyboardInterrupt:
            self.out("\nInterrupted. Exiting.")
        finally:
            self.system.shutdown()

    def handle_command(self, line: str) -> bool:
        """Process one command line.

        Errors are reported to the user and the loop continues.

        Args:
            line: Raw input line.

        Returns:
            False if the program should exit, True otherwise.
        """
        text = line.strip()
        if not text:
            return True
        if text == "!!":
            if not self.command_history:
                self.out("No previous command.")
                return True
            text = self.command_history[-1]
        elif text.startswith("!") and text[1:].isdigit():
            index = int(text[1:]) - 1
            if not 0 <= index < len(self.command_history):
                self.out(f"No command with number {text[1:]} in history.")
                return True
            text = self.command_history[index]
        self._record(text)

        tokens = self.tokenize(text)
        command = tokens[0].lower()
        command = ALIASES.get(command, command)
        if command in ("quit", "exit"):
            self.out("Goodbye.")
            self.system.shutdown()
            return False
        handler = self._handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{tokens[0]}'. Type 'help'.")
            return True
        try:
            handler(tokens[1:])
        except ValueError as exc:
            self.out(f"Input error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # Error recovery: keep the system alive.
            logger.exception("Unexpected error handling '%s'", text)
            self.out(f"Unexpected error: {exc}. System state preserved.")
        return True

    def _record(self, text: str) -> None:
        """Append a command to the bounded history."""
        self.command_history.append(text)
        limit = int(config.PARAMS["history_limit"])
        if len(self.command_history) > limit:
            del self.command_history[: len(self.command_history) - limit]

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Place an order and simulate its delivery.

        Coordinates may be given inline or entered at prompts.
        """
        if args:
            coords = self.parse_coordinates(args)
        else:
            coords = []
            labels = [
                "Restaurant X",
                "Restaurant Y",
                "Customer X",
                "Customer Y",
            ]
            for label in labels:
                raw = self._input(f"  {label} (0-800): ")
                coords.extend(self.parse_coordinates([raw.strip()]))

        result = self.system.submit_order(coords)
        order = result["order"]
        self.out(
            f"Order #{order.id} accepted. Restaurant grid centre "
            f"{order.restaurant_pos}, customer grid centre "
            f"{order.customer_pos}."
        )
        if result["new_riders"]:
            for rider in result["new_riders"]:
                self.out(f"New rider #{rider.rider_id} recruited.")
        else:
            self.out("No new rider recruited.")
        self.out(f"System funds: {self.system.funds}")

        rider = result["rider"]
        if rider is None:
            self.out(
                "No rider available; the order is queued. Use 'wait' to "
                "advance time."
            )
            return

        self.out(
            f"Assigned to rider #{rider.rider_id} "
            f"(speed {rider.speed} units/tick). Simulating delivery..."
        )
        if not self.system.run_until_complete(order):
            self.out(
                f"Order #{order.id} was not completed within the tick limit."
            )
            return
        self.out(
            f"Order #{order.id} delivered. Start tick {order.start_time}, "
            f"completion tick {order.completion_time}, time taken "
            f"{order.time_taken} ticks, distance {order.distance:.1f} units."
        )
        self.out(self.display.render_route(rider, order))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self.out(self.display.render_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self.out(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded rider status change."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.out(
            self.display.render_map(
                self.system.riders, self.system.order_manager.active_orders()
            )
        )

    def cmd_wait(self, args: List[str]) -> None:
        """Advance the simulation by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("wait count must be an integer") from None
        if not 1 <= count <= 10000:
            raise ValueError("wait count must be between 1 and 10000")
        for _ in range(count):
            completed = self.system.tick()
            for order in completed:
                self.out(
                    f"[tick {self.system.current_tick}] Order #{order.id} "
                    f"delivered (time taken {order.time_taken} ticks)."
                )
        self.out(f"Simulated tick: {self.system.current_tick}")

    def cmd_remove(self, args: List[str]) -> None:
        """Remove an idle rider with no orders."""
        if len(args) != 1:
            raise ValueError("Usage: remove <rider_id>")
        try:
            rider_id = int(args[0])
        except ValueError:
            raise ValueError("rider_id must be an integer") from None
        if self.system.remove_rider(rider_id):
            self.out(f"Rider #{rider_id} removed.")
        else:
            self.out(
                f"Rider #{rider_id} cannot be removed (not found, busy, or "
                "has orders)."
            )

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        if self.system.save_state(path):
            self.out(f"State saved to {path}.")
        else:
            self.out(f"Could not save state to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self.out("History is empty.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self.out(f"  {index}: {command}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self.out(HELP_TEXT)
