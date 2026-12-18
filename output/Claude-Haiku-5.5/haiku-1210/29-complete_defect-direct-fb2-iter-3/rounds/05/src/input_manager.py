"""Command parsing, validation and dispatch for the command-line menu."""

import logging

import config
import globalvar
from display import DisplayManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x,y then customer x,y)
                       Values 0-800; prompts for any missing value.
  status (s)           Funds, rider count, and each rider's state/orders
  orders (o)           Details of all orders
  riders (r)           Status-change log of every rider
  map (m)              ASCII map of riders and orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  history              Show the command history
  help (h, ?)          Show this help
  quit (q) / exit (x)  Exit the program"""

ALIASES = {
    "a": "start",
    "order": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


class InputManager:
    """Parses user commands and invokes the matching handler."""

    def __init__(self):
        """Create the manager with its command table and display helper."""
        self.display = DisplayManager()
        self.history = []
        self.commands = {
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

    def process(self, line: str) -> bool:
        """Process one command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            False if the program should exit, True otherwise.
        """
        text = line.strip()
        if not text:
            return True
        self.history.append(text)
        parts = text.split()
        command = ALIASES.get(parts[0].lower(), parts[0].lower())
        handler = self.commands.get(command)
        if handler is None:
            print(f"Unknown command '{parts[0]}'. Type 'help' for the list.")
            return True
        result = handler(parts[1:])
        return result is not False

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinate(raw: str, label: str) -> int:
        """Parse and validate a single coordinate.

        Args:
            raw: Text entered by the user.
            label: Human-readable name used in error messages.

        Returns:
            The integer value.

        Raises:
            ValueError: If the value is not an integer or is out of range.
        """
        try:
            value = int(raw)
        except ValueError:
            raise ValueError(f"{label}: '{raw}' is not an integer") from None
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"{label}: {value} is out of range "
                f"{config.COORD_MIN}-{config.COORD_MAX}"
            )
        return value

    def read_coordinates(self, args) -> list:
        """Collect four coordinates from arguments or interactive prompts.

        Args:
            args: Tokens following the ``start`` command.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If too many or invalid values were given.
        """
        tokens = []
        for arg in args:
            tokens.extend(t for t in arg.replace(",", " ").split() if t)
        if len(tokens) > 4:
            raise ValueError(f"expected 4 values, got {len(tokens)}")
        values = []
        for index, label in enumerate(COORD_LABELS):
            if index < len(tokens):
                raw = tokens[index]
            else:
                raw = input(f"{label} (0-{config.COORD_MAX}): ")
            values.append(self.parse_coordinate(raw.strip(), label))
        return values

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args) -> None:
        """Create an order, recruit if funds allow, assign and show route."""
        try:
            rx, ry, cx, cy = self.read_coordinates(args)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        except EOFError:
            print("Input cancelled.")
            return

        system = SystemManager()
        new_riders = system.check_recruitment()
        order = OrderManager.create_order((rx, ry), (cx, cy))
        rider = OrderManager.assign_order(order)

        lines = [
            f"Order #{order.id} created.",
            f"Restaurant: input ({rx},{ry}) -> cell centre {order.restaurant}",
            f"Customer:   input ({cx},{cy}) -> cell centre {order.customer}",
        ]
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            lines.append(f"New rider(s) recruited: {ids}")
        else:
            lines.append("No new rider recruited.")
        if rider is None:
            lines.append("No rider available; the order is queued and will "
                         "be assigned on a later tick.")
        else:
            lines.append(
                f"Assigned to rider {rider.rider_id} (position "
                f"({rider.x},{rider.y}), speed {rider.speed}); the rider "
                f"accepts it on the next tick."
            )
            lines.append(self.display.render_route(rider, order))
        print("\n".join(lines))

    def cmd_status(self, args) -> None:
        """Print funds, rider count and each rider's state and orders."""
        system = SystemManager()
        print(self.display.render_status(
            system.get_funds(), system.get_riders(),
            globalvar.get_value("tick", 0)))

    def cmd_orders(self, args) -> None:
        """Print details of every order."""
        print(self.display.render_orders(
            globalvar.get_value("orders", [])))

    def cmd_riders(self, args) -> None:
        """Print the status-change log of every rider."""
        print(self.display.render_riders(SystemManager().get_riders()))

    def cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=SystemManager().get_riders(),
            orders=OrderManager.active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print(f"Input error: '{args[0]}' is not an integer")
                return
            if not 1 <= count <= 1000:
                print("Input error: tick count must be between 1 and 1000")
                return
        system = SystemManager()
        for _ in range(count):
            system.tick()
        print(f"Advanced {count} tick(s). Now at tick "
              f"{globalvar.get_value('tick', 0)}, funds "
              f"{system.get_funds()}, riders {len(system.get_riders())}.")

    def cmd_history(self, args) -> None:
        """Print the commands entered so far."""
        if not self.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Shut the system down and signal the main loop to exit."""
        SystemManager().shutdown()
        print("Shutting down.")
        return False
