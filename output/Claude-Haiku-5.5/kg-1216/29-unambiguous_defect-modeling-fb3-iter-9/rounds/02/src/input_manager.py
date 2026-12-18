"""Command parsing, validation, command history and the interactive loop."""

import logging
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from display import DisplayManager
from order_model import validate_order_input
from path_planner import MAP_SIZE, PathPlanner

try:  # Optional: enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (a)  Create an order: restaurant then customer coordinates (0-800).
                            Without arguments you will be prompted step by step.
  status               (s)  Show funds, riders, states and order lists.
  orders               (o)  Show all orders with times, distance and rider.
  riders               (r)  Show every recorded rider status change.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance simulated time by n ticks (default 1).
  save [path]               Save the simulation state to JSON.
  history              (h)  Show command history.
  !!                        Repeat the previous command.
  help                 (?)  Show this help.
  quit                 (q)  Exit the program (also: exit).
"""

logger = logging.getLogger("dispatch.input")


def _path_length(points: Sequence[Tuple[int, int]]) -> int:
    """Return the total Manhattan length of a polyline."""
    total = 0
    for a, b in zip(points, points[1:]):
        total += abs(a[0] - b[0]) + abs(a[1] - b[1])
    return total


class InputManager:
    """Interactive command-line controller for the dispatch simulator.

    Attributes:
        system: The :class:`system.SystemManager` being controlled.
        order_manager: Creates and dispatches orders.
        display: Renders text output.
        command_history: Every accepted command line in order.
    """

    def __init__(self, system: Any, order_manager: Any, display: DisplayManager,
                 input_func: Optional[Callable[[str], str]] = None,
                 output_func: Optional[Callable[..., None]] = None) -> None:
        """Create the input manager.

        Args:
            system: System manager instance.
            order_manager: Order manager instance.
            display: Display manager instance.
            input_func: Function used to read lines (defaults to ``input``).
            output_func: Function used to print lines (defaults to ``print``).
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.planner = PathPlanner()
        self.command_history: List[str] = []
        self._input = input_func or input
        self._output = output_func or print
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start, "a": self._cmd_start,
            "status": self._cmd_status, "s": self._cmd_status,
            "orders": self._cmd_orders, "o": self._cmd_orders,
            "riders": self._cmd_riders, "r": self._cmd_riders,
            "map": self._cmd_map, "m": self._cmd_map,
            "tick": self._cmd_tick, "t": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history, "hist": self._cmd_history,
            "help": self._cmd_help, "h": self._cmd_help, "?": self._cmd_help,
            "quit": self._cmd_quit, "exit": self._cmd_quit, "q": self._cmd_quit,
        }

    def say(self, text: str = "") -> None:
        """Print a line of output.

        Args:
            text: Text to print.
        """
        self._output(text)

    # ------------------------------------------------------------- validation
    def parse_coordinates(self, tokens: Sequence[str]) -> List[int]:
        """Parse and validate four integer coordinates.

        Args:
            tokens: Four string tokens.

        Returns:
            ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: With a user-facing message if the input is invalid.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        validate_order_input(values)
        return values

    # ------------------------------------------------------------------- loop
    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self.say("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.say()
                self.say("Exiting.")
                self.system.stop()
                break
            self.handle_command(line)

    def handle_command(self, line: str) -> None:
        """Parse and execute one command line, reporting any errors.

        Args:
            line: Raw input line.
        """
        text = (line or "").strip()
        if not text:
            return
        if text == "!!":
            if not self.command_history:
                self.say("No previous command.")
                return
            text = self.command_history[-1]
            self.say(f"Repeating: {text}")
        self.command_history.append(text)
        tokens = text.split()
        name = tokens[0].lower()
        handler = self._commands.get(name)
        if handler is None:
            self.say(f"Unknown command '{name}'. Type 'help' for the list of commands.")
            return
        try:
            handler(tokens[1:])
        except ValueError as exc:
            self.say(f"Input error: {exc}")
        except RuntimeError as exc:
            self.say(f"Dispatch error: {exc}")
        except Exception:  # noqa: BLE001 - never crash the interactive loop
            logger.exception("Unexpected error executing '%s'", text)
            self.say("Unexpected internal error; the system state was preserved.")

    # --------------------------------------------------------------- commands
    def _cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order, prompting for coordinates if needed."""
        if args:
            coords = self.parse_coordinates(args)
        else:
            coords = self._prompt_coordinates()
            if coords is None:
                self.say("Order cancelled.")
                return
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        order = self.order_manager.create_order(restaurant, customer)
        rider, is_new = self.order_manager.dispatch(order)

        route_points = [rider.position]
        route_points += self.planner.plan(rider.position, order.restaurant_pos)
        route_points += self.planner.plan(order.restaurant_pos, order.customer_pos)
        total = _path_length(route_points)
        eta = math.ceil(total / rider.speed) if rider.speed > 0 else 0

        self.say(f"Order #{order.id} accepted.")
        self.say(f"  Restaurant grid position: {order.restaurant_pos}")
        self.say(f"  Customer grid position:   {order.customer_pos}")
        if is_new:
            self.say(f"  New rider added: yes (rider {rider.rider_id}, recruitment cost "
                     f"{self.system.rider_recruitment_cost})")
        else:
            self.say("  New rider added: no")
        self.say(f"  Assigned rider: {rider.rider_id} (speed {rider.speed} units/tick, "
                 f"status {rider.state_name}, queued orders {len(rider.orders)})")
        self.say(f"  Route length: {total} units, estimated time: {eta} ticks")
        self.say(self.display.render_map(self.system.riders, [order], route_points))

    def _prompt_coordinates(self) -> Optional[List[int]]:
        """Prompt for four coordinates until valid input or cancellation.

        Returns:
            The validated coordinates, or None if the user cancelled.
        """
        self.say("Enter: restaurant_x restaurant_y customer_x customer_y (0-800), blank to cancel.")
        while True:
            try:
                line = self._input("start> ")
            except (EOFError, KeyboardInterrupt):
                return None
            text = (line or "").strip()
            if not text:
                return None
            try:
                return self.parse_coordinates(text.split())
            except ValueError as exc:
                self.say(f"Input error: {exc}. Try again or press Enter to cancel.")

    def _cmd_status(self, args: List[str]) -> None:
        """Show the status snapshot."""
        self.say(self.display.render_status(self.system.funds, self.system.current_tick,
                                            self.system.riders))

    def _cmd_orders(self, args: List[str]) -> None:
        """Show the order table."""
        self.say(self.display.render_orders(self.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show every rider status change."""
        self.say(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.say(self.display.render_map(self.system.riders, self.order_manager.orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time, reporting deliveries along the way."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
            if not 1 <= steps <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        for _ in range(steps):
            before = {o.id for o in self.order_manager.orders if o.status == "completed"}
            self.system.tick()
            for order in self.order_manager.orders:
                if order.status == "completed" and order.id not in before:
                    self.say(f"  tick {self.system.current_tick}: order #{order.id} delivered "
                             f"by rider {order.rider_id} (time taken {order.time_taken})")
        self.say(f"Simulation time is now {self.system.current_tick}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to JSON."""
        try:
            path = self.system.save_state(args[0] if args else None)
        except OSError as exc:
            raise RuntimeError(f"could not save state: {exc}") from exc
        self.say(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self.say("No commands in history.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self.say(f"{index:>4}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self.say(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.say("Goodbye.")
