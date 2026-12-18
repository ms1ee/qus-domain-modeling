"""Input manager: command parsing, validation, history and dispatch."""

import logging
from typing import Callable, Dict, List, Optional, Sequence

from display import DisplayManager
from grid_map import DEFAULT_GRID, validate_coordinate
from order import OrderManager
from path_planner import PathPlanner
from config import STATE_FILE

logger = logging.getLogger(__name__)

MAX_TICKS_PER_COMMAND = 1000


def parse_coordinates(tokens: Sequence[str]) -> List[int]:
    """Parse and validate four coordinate tokens.

    Args:
        tokens: Exactly four strings: restaurant_x, restaurant_y,
            customer_x, customer_y.

    Returns:
        The four integers in order.

    Raises:
        ValueError: If the count, type or range of a value is invalid.
    """
    if len(tokens) != 4:
        raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                         "customer_x customer_y")
    names = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")
    values: List[int] = []
    for name, token in zip(names, tokens):
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{name} '{token}' is not an integer") from None
        values.append(validate_coordinate(value, name))
    return values


class InputManager:
    """Reads commands, validates them and invokes the matching handler.

    Attributes:
        system: The SystemManager.
        order_manager: The OrderManager.
        display: The DisplayManager.
        command_history: Every command entered, in order.
    """

    SHORTCUTS: Dict[str, str] = {
        "n": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "q": "quit",
        "exit": "quit",
    }

    def __init__(self, system, order_manager: OrderManager,
                 display: DisplayManager,
                 input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the input manager and wire up command handlers."""
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history: List[str] = []
        self._input = input_func
        self._output = output_func
        self._planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], Optional[bool]]] = {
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
        }

    def _out(self, text: str) -> None:
        """Write a line to the output function."""
        self._output(text)

    def read_line(self) -> str:
        """Read one command line; EOF or Ctrl+C is treated as 'quit'."""
        try:
            return self._input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            self._out("")
            return "quit"

    def handle(self, line: str) -> bool:
        """Process one command line.

        Args:
            line: Raw user input.

        Returns:
            False if the program should exit, True otherwise.
        """
        text = (line or "").strip()
        if not text:
            return True
        if text == "!!":
            if not self.command_history:
                self._out("No previous command to repeat.")
                return True
            text = self.command_history[-1]
            self._out(f"Repeating: {text}")
        self.command_history.append(text)

        tokens = text.split()
        name = tokens[0].lower()
        name = self.SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self._out(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return True
        try:
            result = handler(tokens[1:])
        except ValueError as exc:
            self._out(f"Input error: {exc}")
            return True
        except Exception:  # error recovery: keep the simulation alive
            logger.exception("Unexpected error while running '%s'", text)
            self._out("An unexpected error occurred; the system state was kept. "
                      "Please try again.")
            return True
        return result is not False

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it."""
        if not args:
            args = self._input("Enter restaurant_x restaurant_y "
                               "customer_x customer_y: ").split()
        rx, ry, cx, cy = parse_coordinates(args)
        result = self.order_manager.submit_order(rx, ry, cx, cy)
        order = result["order"]
        rider = result["rider"]

        res_cell = DEFAULT_GRID.cell_of(rx, ry)
        cus_cell = DEFAULT_GRID.cell_of(cx, cy)
        self._out(f"Order #{order.id} created at tick {order.start_time}")
        self._out(f"Restaurant grid cell {res_cell} -> centre "
                  f"({order.restaurant_x}, {order.restaurant_y})")
        self._out(f"Customer grid cell {cus_cell} -> centre "
                  f"({order.customer_x}, {order.customer_y})")
        if result["new_rider"]:
            self._out(f"New rider added: {result['recruited']} recruited "
                      f"(funds now {self.system.funds})")
        else:
            self._out("No new rider added.")

        if rider is None:
            self._out("No rider available: order is pending until a rider "
                      "can be recruited.")
            return

        self._out(f"Order #{order.id} assigned to rider #{rider.rider_id}")
        restaurant = (order.restaurant_x, order.restaurant_y)
        customer = (order.customer_x, order.customer_y)
        route = self._planner.plan_route((rider.x, rider.y), restaurant)
        route += self._planner.plan_route(restaurant, customer)[1:]
        self._out(self.display.format_route_summary(rider.speed, route))
        self._out(self.display.render_map(riders=[rider], orders=[order],
                                          route=route))

    def _cmd_status(self, args: List[str]) -> None:
        """Print funds, rider states and assigned orders."""
        self._out(self.display.format_status(
            self.system, len(self.order_manager.pending)))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders."""
        self._out(self.display.format_orders(self.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the event log for all riders."""
        self._out(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self._out(self.display.render_map(
            riders=self.system.riders,
            orders=self.order_manager.active_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and "
                             f"{MAX_TICKS_PER_COMMAND}")
        before = len(self.order_manager.completed_orders())
        for _ in range(count):
            self.system.tick()
            self.order_manager.process_pending()
        finished = len(self.order_manager.completed_orders()) - before
        self._out(f"Advanced {count} tick(s). Current tick: "
                  f"{self.system.current_tick}, funds: {self.system.funds}, "
                  f"orders completed: {finished}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the system state."""
        path = args[0] if args else self.system.config.get("state_file", STATE_FILE)
        try:
            written = self.system.save_state(path)
        except OSError as exc:
            self._out(f"Could not save state: {exc}")
            return
        self._out(f"State saved to {written}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.command_history:
            self._out("No commands entered yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._out(f"{index:>4}  {command}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the list of available commands."""
        self._out("\n".join([
            "Commands:",
            "  start [rx ry cx cy]  create an order (prompts if no values)  [n]",
            "  status               funds, riders and their orders          [s]",
            "  orders               details for all orders                  [o]",
            "  riders               every rider status change               [r]",
            "  map                  ASCII map of riders and orders          [m]",
            "  tick [n]             advance the simulation n ticks (default 1) [t]",
            "  save [path]          save a JSON snapshot",
            "  history              list entered commands",
            "  !!                   repeat the last command",
            "  help                 show this help                          [h]",
            "  quit / exit          leave the program                       [q]",
            "Coordinates range from 0 to 800.",
        ]))

    def _cmd_quit(self, args: List[str]) -> bool:
        """Signal the main loop to exit."""
        self._out("Goodbye.")
        return False
