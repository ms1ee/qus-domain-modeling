"""Command parsing, validation and the interactive command loop."""

import logging
import re
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from globalvar import get_value
from order_model import to_cell_center
from path_planner import MAP_SIZE, PathPlanner

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four numbers if omitted.
  status               Show funds, tick and every rider's state.
  orders               Show all orders with timing and distance.
  riders               Show the event log of every rider.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [path]          Save state as JSON (default dispatch_state.json).
  history              Show command history.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, t, h, ?, q, x; '!!' repeats the last command,
'!n' repeats history entry n."""


class InputManager:
    """Parses and dispatches user commands.

    Attributes:
        command_history: Executed commands, oldest first.
        system: The SystemManager being controlled.
        display: DisplayManager used for output.
    """

    ALIASES = {
        "s": "start", "st": "status", "o": "orders", "r": "riders",
        "m": "map", "t": "tick", "sv": "save", "h": "help", "?": "help",
        "q": "quit", "x": "exit",
    }

    def __init__(self, system, display: Optional[DisplayManager] = None,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        self.system = system
        self.display = display or DisplayManager()
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    def _say(self, text: str) -> None:
        """Write a line to the output."""
        self._output(text)

    def run(self) -> None:
        """Run the interactive loop until the system stops."""
        self._say("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._say("")
                break
            self.process(line)

    def process(self, line: str) -> bool:
        """Parse and execute one command line.

        Args:
            line: Raw user input.

        Returns:
            True if the line was handled (errors are reported, not raised).
        """
        line = (line or "").strip()
        if not line:
            return True
        try:
            resolved = self._resolve_history(line)
            if resolved is None:
                return True
            self.command_history.append(resolved)
            parts = resolved.split()
            cmd = self.ALIASES.get(parts[0].lower(), parts[0].lower())
            handler = self._handlers.get(cmd)
            if handler is None:
                self._say(f"Unknown command '{cmd}'. Type 'help' for a list.")
                return True
            handler(parts[1:])
        except (ValueError, TypeError) as exc:
            self._say(f"Input error: {exc}")
        except Exception as exc:  # error recovery: keep the loop alive
            logger.exception("Command failed")
            self._say(f"Unexpected error: {exc}. System state preserved.")
        return True

    def _resolve_history(self, line: str) -> Optional[str]:
        """Expand '!!' and '!n' shortcuts into a concrete command."""
        if line == "!!":
            if not self.command_history:
                self._say("No previous command.")
                return None
            return self.command_history[-1]
        match = re.fullmatch(r"!(\d+)", line)
        if match:
            index = int(match.group(1))
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._say(f"No history entry {index}.")
            return None
        return line

    def _read_coordinates(self, args: List[str]) -> List[int]:
        """Read and validate four integer coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens: List[str] = []
        for arg in args:
            tokens.extend(t for t in arg.replace(",", " ").split() if t)
        if not tokens:
            prompt = self._input(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            tokens = [t for t in prompt.replace(",", " ").split() if t]
        if len(tokens) != 4:
            raise ValueError("expected 4 integer coordinates: "
                             "restaurant_x restaurant_y customer_x customer_y")
        values: List[int] = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} out of range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and simulate until delivery."""
        rx, ry, cx, cy = self._read_coordinates(args)
        system = self.system
        new_rider = system.check_recruitment()
        if new_rider is not None:
            self._say(f"New rider #{new_rider.rider_id} recruited "
                      f"(funds now {system.funds}).")
        else:
            self._say(f"No new rider added (funds {system.funds}).")

        if not system.rider_list:
            self._say(f"No riders available: funds {system.funds} below "
                      f"recruitment threshold {system.config['recruit_threshold']}.")
            return

        order = system.order_manager.create_order((rx, ry), (cx, cy))
        rider = system.order_manager.assign_order(order)
        if rider is None:
            self._say("No rider could be assigned to this order.")
            return

        self._say(f"Order #{order.id}: restaurant grid centre "
                  f"({order.restaurant_x},{order.restaurant_y}), customer grid "
                  f"centre ({order.customer_x},{order.customer_y}).")
        self._say(f"Assigned to rider #{rider.rider_id} (speed {rider.speed}).")
        route = PathPlanner().plan_route(
            (rider.x, rider.y),
            [(order.restaurant_x, order.restaurant_y),
             (order.customer_x, order.customer_y)],
            rider.speed)
        self._say(f"Planned route distance {route.total_distance:.0f}, "
                  f"estimated time {route.estimated_time} tick(s).")
        self._say(self.display.render_map(
            riders=[rider], orders=[order], route_waypoints=route.waypoints))

        max_ticks = int(system.config["max_ticks_per_order"])
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            system.tick()
            ticks += 1

        if order.status == "completed":
            self._say(f"Order #{order.id} delivered by rider #{rider.rider_id}: "
                      f"start tick {order.start_time}, completed tick "
                      f"{order.completion_time}, time taken {order.time_taken}, "
                      f"distance {order.distance:.0f}. Funds now {system.funds}.")
            self._say(self.display.render_map(
                riders=[rider], orders=[order], route_waypoints=route.waypoints))
        else:
            self._say(f"Order #{order.id} not completed within {max_ticks} ticks.")

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self._say(self.display.render_status(self.system))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        self._say(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log of every rider."""
        self._say(self.display.render_rider_logs(self.system.rider_list))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the map with riders and active orders."""
        self._say(self.display.render_map(
            riders=self.system.rider_list,
            orders=self.system.order_manager.active_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer")
            if count < 1:
                raise ValueError("tick count must be at least 1")
        for _ in range(count):
            self.system.tick()
        self._say(f"Advanced {count} tick(s); current tick {self.system.current_tick}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
            self._say(f"State saved to {path}.")
        except OSError as exc:
            self._say(f"Could not save state: {exc}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._say("No commands yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._say(f"  {index:>3}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self._say(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()
        self._say("Goodbye.")
