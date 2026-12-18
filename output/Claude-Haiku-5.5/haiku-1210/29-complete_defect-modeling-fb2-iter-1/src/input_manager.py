"""Command-line input handling: parsing, validation, dispatch and history."""

import logging

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    readline = None

from config import STATE_FILE
from grid import Grid

logger = logging.getLogger(__name__)

MAX_HISTORY = 1000

COMMAND_ALIASES = {
    "s": "start",
    "start": "start",
    "st": "status",
    "status": "status",
    "o": "orders",
    "orders": "orders",
    "r": "riders",
    "riders": "riders",
    "m": "map",
    "map": "map",
    "h": "history",
    "history": "history",
    "save": "save",
    "help": "help",
    "?": "help",
    "q": "quit",
    "quit": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant x y, customer x y (0-800).
                            Runs the simulation until the order is delivered.
  status               (st) System funds, time, and every rider's state and orders.
  orders               (o)  All orders with time, locations, distance and rider.
  riders               (r)  Status change log for every rider.
  map                  (m)  ASCII map with riders and active orders.
  history              (h)  Commands entered this session.
  save [file]               Save the system state to a JSON file.
  !!                        Repeat the previous command.
  help                 (?)  Show this help.
  quit                 (q)  Exit (also: exit)."""


class InputManager:
    """Parses and dispatches user commands.

    Attributes:
        system: The SystemManager being controlled.
        display: The DisplayManager used for output.
        command_history: Commands entered so far.
    """

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Function used to read a line (injectable).
            output_func: Function used to print text (injectable).
        """
        self.system = system
        self.display = display
        self._input = input_func
        self._print = output_func
        self.command_history = []

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings.

        Returns:
            List of four validated integers.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        tokens = list(tokens)
        if len(tokens) != 4:
            raise ValueError(
                "expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            Grid.validate_coordinate(value)
            values.append(value)
        return values

    def run(self):
        """Run the interactive loop until the system stops or input ends."""
        self._print("Food Delivery Dispatch System. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("")
                break
            self.handle_command(line)

    def handle_command(self, line):
        """Execute one command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            True if the system is still running.
        """
        text = (line or "").strip()
        if not text:
            return self.system.running_state
        if text == "!!":
            if not self.command_history:
                self._print("No previous command.")
                return self.system.running_state
            text = self.command_history[-1]
            self._print(f"Repeating: {text}")

        self.command_history.append(text)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[: len(self.command_history) - MAX_HISTORY]

        tokens = text.split()
        command = COMMAND_ALIASES.get(tokens[0].lower())
        if command is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return self.system.running_state

        handler = getattr(self, f"_cmd_{command}")
        try:
            handler(tokens[1:])
        except (ValueError, RuntimeError) as exc:
            self._print(f"Error: {exc}")
        except Exception:  # Defensive: keep the program alive.
            logger.exception("Unexpected error while executing '%s'", text)
            self._print("Unexpected internal error; consistency check was run. See log for details.")
            self.system.check_consistency()
        return self.system.running_state

    def _cmd_start(self, args):
        """Handle the start command (order input)."""
        tokens = list(args)
        if not tokens:
            self._print("Enter restaurant_x restaurant_y customer_x customer_y (integers 0-800):")
            tokens = self._input("order> ").split()
        coords = self.parse_coordinates(tokens)
        result = self.system.place_order(coords[:2], coords[2:])
        self._show_order_result(result)

    def _show_order_result(self, result):
        """Print the summary and route map for a completed order."""
        order = result["order"]
        rider = result["rider"]
        rcol, rrow = Grid.cell_index(order.restaurant_x), Grid.cell_index(order.restaurant_y)
        ccol, crow = Grid.cell_index(order.customer_x), Grid.cell_index(order.customer_y)
        recruit_text = f"yes (R{rider.rider_id} joined)" if result["new_rider"] else "no"
        self._print(f"Order #{order.id} created.")
        self._print(
            f"Restaurant (S): grid ({rcol},{rrow}) centre ({order.restaurant_x},{order.restaurant_y})"
        )
        self._print(
            f"Customer   (C): grid ({ccol},{crow}) centre ({order.customer_x},{order.customer_y})"
        )
        self._print(f"New rider recruited: {recruit_text}")
        self._print(
            f"Assigned rider: R{rider.rider_id}, speed {rider.speed} units/tick, "
            f"special case: {'yes' if rider.special_case else 'no'}"
        )
        self._print("Route map:")
        self._print(self.display.render_order_route(order))
        self._print(
            f"Delivered: time {order.time_taken} ticks, distance {order.distance:.1f} units, "
            f"completed at tick {order.completion_time}."
        )

    def _cmd_status(self, args):
        """Handle the status command."""
        self._print(self.display.format_status(self.system))

    def _cmd_orders(self, args):
        """Handle the orders command."""
        self._print(self.display.format_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args):
        """Handle the riders command."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Handle the map command."""
        self._print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.system.order_manager.active_orders(),
            )
        )

    def _cmd_history(self, args):
        """Handle the history command."""
        if not self.command_history:
            self._print("No commands yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {entry}")

    def _cmd_save(self, args):
        """Handle the save command."""
        path = args[0] if args else STATE_FILE
        self.system.save_state(path)
        self._print(f"State saved to {path}")

    def _cmd_help(self, args):
        """Handle the help command."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Handle the quit/exit command."""
        self.system.running_state = False
        self._print("Goodbye.")
