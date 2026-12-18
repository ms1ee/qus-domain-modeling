"""Command parsing, input validation and command dispatch for the console UI."""

import logging
import math
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from grid import validate_point
from path_planner import get_default_planner
from config import runtime_config

logger = logging.getLogger(__name__)

SHORTCUTS: Dict[str, str] = {
    "st": "start",
    "ss": "status",
    "od": "orders",
    "rd": "riders",
    "m": "map",
    "t": "tick",
    "hi": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

MAX_TICKS_PER_COMMAND = 1000

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Coordinates range 0-800 (8x8 grid, 100 units per cell). Type 'help' for commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Place an order (restaurant, then customer) and run it to delivery
  status    (ss)        Show funds, riders and their current orders
  orders    (od)        Show all orders
  riders    (rd)        Show every rider status change
  map       (m)         Show the ASCII map with riders and active orders
  tick [n]  (t)         Advance the simulation by n ticks (default 1)
  history   (hi)        Show previously entered commands
  !!                    Repeat the previous command
  help      (h, ?)      Show this help
  quit      (q)         Exit the program (exit (x) also works)
Legend: R rider, S restaurant, C customer, # street, . block, * route"""


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Parse and validate four integer coordinates.

    Args:
        tokens: Exactly four strings: restaurant x, restaurant y, customer x,
            customer y.

    Returns:
        The four integers in the same order.

    Raises:
        ValueError: If the count, type or range of any value is invalid.
    """
    if len(tokens) != 4:
        raise ValueError(f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
    values: List[int] = []
    for token in tokens:
        try:
            values.append(int(token))
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
    validate_point(values[0], values[1])
    validate_point(values[2], values[3])
    return values


class InputManager:
    """Reads user commands, validates them and invokes the matching handler."""

    def __init__(
        self,
        system,
        display: DisplayManager,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        """Create the input manager.

        Args:
            system: The ``SystemManager`` instance.
            display: Renderer used for all output blocks.
            input_func: Function used to read a line (injectable for testing).
            output_func: Function used to write output (injectable for testing).
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def say(self, text: str = "") -> None:
        """Write a line of output."""
        self._output(text)

    def run(self) -> None:
        """Run the interactive loop until the system stops or input ends."""
        self.say(WELCOME)
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
                self.handle_line(line)
            except (EOFError, KeyboardInterrupt):
                self.say()
                self.system.shutdown()
                break

    def handle_line(self, line: Optional[str]) -> bool:
        """Parse and execute a single command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            True when the system is still running afterwards.
        """
        text = (line or "").strip()
        if not text:
            return self.system.running_state
        if text == "!!":
            if not self.command_history:
                self.say("No previous command to repeat.")
                return self.system.running_state
            text = self.command_history[-1]
            self.say(f"Repeating: {text}")
        self.command_history.append(text)

        tokens = text.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        handler = self._commands.get(name)
        if handler is None:
            self.say(f"Unknown command '{tokens[0]}'. Type 'help' for a list of commands.")
            return self.system.running_state
        try:
            handler(tokens[1:])
        except ValueError as exc:
            self.say(f"Input error: {exc}")
        except Exception:
            logger.exception("Command '%s' failed", text)
            self.say("Unexpected error while running the command; system state preserved.")
        return self.system.running_state

    def cmd_start(self, args: List[str]) -> None:
        """Place an order and simulate it until delivery.

        Args:
            args: Either four coordinates, or nothing to be prompted for them.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        if args:
            tokens = [part for arg in args for part in arg.replace(",", " ").split()]
        else:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y (0-800): "
            tokens = self._input(prompt).replace(",", " ").split()
        rx, ry, cx, cy = parse_coordinates(tokens)
        self._place_order(rx, ry, cx, cy)

    def _place_order(self, rx: int, ry: int, cx: int, cy: int) -> None:
        """Create, assign and simulate an order.

        Args:
            rx: Restaurant x coordinate.
            ry: Restaurant y coordinate.
            cx: Customer x coordinate.
            cy: Customer y coordinate.
        """
        system = self.system
        order_manager = system.order_manager
        recruited = system.check_recruitment()
        if not system.riders:
            self.say(
                f"Order rejected: no rider is available and funds ({system.funds}) "
                f"are below the recruitment threshold."
            )
            return

        order = order_manager.create_order((rx, ry), (cx, cy))
        rider = order_manager.assign_order(order)
        if rider is None:
            order_manager.cancel_order(order)
            self.say("Order rejected: no rider could be assigned.")
            return

        restaurant = order.restaurant_pos
        customer = order.customer_pos
        planner = get_default_planner()
        planned = (
            planner.plan(rider.position, restaurant).total_distance
            + planner.plan(restaurant, customer).total_distance
        )
        ticks_estimate = math.ceil(planned / rider.speed) if planned else 0

        self.say(f"Order #{order.id} accepted.")
        self.say(f"  Restaurant (S): input ({rx},{ry}) -> grid center {restaurant}")
        self.say(f"  Customer   (C): input ({cx},{cy}) -> grid center {customer}")
        if recruited is not None:
            self.say(f"  New rider recruited: #{recruited.rider_id}")
        else:
            self.say("  New rider recruited: no")
        self.say(
            f"  Assigned rider: #{rider.rider_id} at {rider.position}, "
            f"speed {rider.speed} units/tick"
        )
        self.say(
            f"  Planned distance {planned} units (about {ticks_estimate} ticks "
            f"if no other orders are queued)"
        )

        trajectory = [rider.position]
        max_ticks = int(runtime_config("max_ticks_per_order", 500))
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            system.tick()
            ticks += 1
            if rider.position != trajectory[-1]:
                trajectory.append(rider.position)

        if order.status == "completed":
            self.say(
                f"Order #{order.id} delivered at tick {order.completion_time} "
                f"(time taken {order.time_taken} ticks, distance {order.distance} units, "
                f"rider #{rider.rider_id})."
            )
        else:
            self.say(
                f"Order #{order.id} not delivered within {max_ticks} ticks "
                f"(status: {order.status}). Use 'tick' to continue the simulation."
            )
        self.say("Route map:")
        self.say(self.display.render_map(riders=system.riders, orders=[order], route=trajectory))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self.say(self.display.render_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self.say(self.display.render_orders(self.system.order_manager.order_list))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of every rider."""
        self.say(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = self.system.order_manager.active_orders()
        self.say(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1 to 1000).

        Raises:
            ValueError: If the count is not a valid integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            recruited = self.system.tick()
            if recruited is not None:
                self.say(f"Tick {self.system.simulated_time}: recruited rider #{recruited.rider_id}")
        self.say(
            f"Advanced {count} tick(s); simulated time is {self.system.simulated_time}, "
            f"funds {self.system.funds}."
        )

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.command_history:
            self.say("No commands entered yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self.say(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the help text."""
        self.say(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the program."""
        self.system.shutdown()
        self.say("Goodbye.")
