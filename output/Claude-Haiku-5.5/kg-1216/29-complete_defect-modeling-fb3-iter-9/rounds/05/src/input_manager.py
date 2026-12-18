"""Command parsing, validation, history and the interactive command loop."""

import logging
from typing import Callable, Dict, List, Tuple

from grid_map import validate_coordinate

logger = logging.getLogger(__name__)

SHORTCUT_KEYS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "sv": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-800)
  status               Funds, riders and their states/orders
  orders               All orders with timing and assignment
  riders               Status-change log of all riders
  map                  ASCII map of riders and active orders
  tick [n]             Advance simulated time by n ticks (default 1)
  save [file]          Save riders and order history to JSON
  history              Show command history
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: s, st, o, r, m, t, sv, hist, h, ?, q, x, !! (repeat last)"""


def parse_coordinates(tokens: List[str]) -> List[int]:
    """Validate four integer tokens as coordinates in the 0-800 range.

    Raises:
        ValueError: On wrong token count, non-integer text or out-of-range values.
    """
    if len(tokens) != 4:
        raise ValueError("expected 4 integers: restaurant_x restaurant_y customer_x customer_y")
    values = []
    for token in tokens:
        try:
            number = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer") from None
        values.append(validate_coordinate(number))
    return values


class InputManager:
    """Reads user commands and dispatches them to the system."""

    def __init__(self, system, display, input_func=input, output_func=print) -> None:
        """Create the command interface.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Function used to read a line (injectable for tests).
            output_func: Function used to print text.
        """
        self.system = system
        self.display = display
        self.command_history: List[str] = []
        self.shortcut_keys: Dict[str, str] = dict(SHORTCUT_KEYS)
        self._input = input_func
        self._output = output_func
        self._commands: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _print(self, text: str = "") -> None:
        self._output(text)

    def parse_command(self, line: str) -> Tuple[str, List[str]]:
        """Split a line into a canonical command name and arguments."""
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        name = self.shortcut_keys.get(name, name)
        return name, tokens[1:]

    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.command_history:
                    self._print("Error: no previous command to repeat.")
                    continue
                line = self.command_history[-1]
                self._print(f"Repeating: {line}")
            self.command_history.append(line)
            self.execute(line)
        self.system.shutdown()

    def execute(self, line: str) -> None:
        """Execute one command line, reporting errors without crashing."""
        name, args = self.parse_command(line)
        handler = self._commands.get(name)
        if handler is None:
            self._print(f"Error: unknown command '{name}'. Type 'help' for commands.")
            return
        try:
            handler(args)
        except (ValueError, TypeError) as exc:
            self._print(f"Input error: {exc}")
        except RuntimeError as exc:
            self._print(f"Error: {exc}")
        except OSError as exc:
            self._print(f"File error: {exc}")
        except Exception:  # keep the console alive in unexpected cases
            logger.exception("unexpected error while running '%s'", name)
            self._print("Unexpected internal error; the system state was preserved.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Place an order, assign a rider and simulate until delivery."""
        if not args:
            raw = self._input("Enter restaurant_x restaurant_y customer_x customer_y (0-800): ")
            args = raw.split()
        values = parse_coordinates(args)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])

        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        if result["new_rider"]:
            self._print(f"New rider #{rider.rider_id} was added (funds reached the threshold).")
        else:
            self._print("No new rider was added.")
        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"Restaurant {restaurant} -> grid center {result['restaurant']}")
        self._print(f"Customer   {customer} -> grid center {result['customer']}")
        self._print(
            f"Assigned to rider #{rider.rider_id} | speed {rider.speed} units/tick | "
            f"estimated distance {order.distance:.0f} units"
        )
        ticks = self.system.run_until_completed(order)
        self._print(
            f"Delivered to customer at tick {order.completion_time} "
            f"(took {ticks} ticks, distance {order.distance:.0f} units)."
        )
        self._print("Route map (* = travelled path):")
        self._print(self.display.render_map(focus_order=order))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        self._print(self.display.render_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Print all order details."""
        self._print(self.display.render_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider status-change log."""
        self._print(self.display.render_rider_log())

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        self._print(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        self._print(
            f"Advanced {count} tick(s). Now at tick {self.system.current_tick}, "
            f"funds {self.system.funds}, riders {len(self.system.riders)}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save state to JSON."""
        path = self.system.save_state(args[0] if args else None)
        self._print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.command_history:
            self._print("No commands yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._print(f"{index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Leave the program."""
        self._print("Goodbye.")
        self.system.is_running = False
