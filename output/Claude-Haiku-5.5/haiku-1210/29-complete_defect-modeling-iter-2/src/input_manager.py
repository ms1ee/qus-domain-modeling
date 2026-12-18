"""Command parsing, validation and the interactive command loop.

Supported commands (shortcut keys in parentheses):
    start (s)     Enter a restaurant and customer coordinate; simulate delivery.
    status (t)    Show funds, tick, and every rider's state.
    orders (o)    Show all orders with their details.
    riders (r)    Show every recorded rider status change.
    map (m)       Show the current map with active orders.
    tick          Advance the simulation by N ticks (default 1).
    save          Save state to JSON (default dispatch_state.json).
    history       Show recent commands.
    !!            Repeat the previous command.
    help (h, ?)   Show help.
    quit (q)      Exit (also: exit).
"""

import logging

from order_model import validate_coordinate

logger = logging.getLogger("dispatch.input")

MAX_HISTORY = 100
MAX_TICK_STEP = 10000
DEFAULT_SAVE_PATH = "dispatch_state.json"

ALIASES = {
    "start": "start",
    "s": "start",
    "status": "status",
    "t": "status",
    "orders": "orders",
    "o": "orders",
    "riders": "riders",
    "r": "riders",
    "map": "map",
    "m": "map",
    "tick": "tick",
    "save": "save",
    "history": "history",
    "help": "help",
    "h": "help",
    "?": "help",
    "quit": "quit",
    "q": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Order delivery: restaurant then customer coordinates (0-800)
  status (t)           System funds, tick, and rider states
  orders (o)           Details of all orders
  riders (r)           Recorded rider status changes
  map (m)              ASCII map with riders and active orders
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save state to JSON
  history              Show command history
  !!                   Repeat the last command
  help (h, ?)          Show this help
  quit (q, exit)       Exit the program"""


class InputManager:
    """Reads, validates and executes user commands.

    Attributes:
        system (SystemManager): The simulation controller.
        display (DisplayManager): Renderer for output.
        command_history (list): Previously executed command lines.
    """

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print output (injectable for tests).
        """
        self.system = system
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.command_history = []
        self._handlers = {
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

    @staticmethod
    def parse_coordinates(text):
        """Parse four integer coordinates separated by spaces or commas.

        Args:
            text: Raw user text.

        Returns:
            List of four validated ints [rx, ry, cx, cy].

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        labels = ["restaurant x", "restaurant y", "customer x", "customer y"]
        values = []
        for token, label in zip(tokens, labels):
            try:
                number = int(token)
            except ValueError:
                raise ValueError(f"{label} '{token}' is not an integer") from None
            values.append(validate_coordinate(number, label))
        return values

    def run(self):
        """Run the interactive loop until the system stops running."""
        self.output("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                self.system.is_running = False
                break
            self.execute(line)

    def execute(self, line):
        """Parse and run one command line.

        Errors are reported to the user and never terminate the loop.

        Args:
            line: Raw command text.
        """
        line = (line or "").strip()
        if not line:
            return
        if line == "!!":
            if not self.command_history:
                self.output("No previous command to repeat.")
                return
            line = self.command_history[-1]
            self.output(f"Repeating: {line}")

        self.command_history.append(line)
        if len(self.command_history) > MAX_HISTORY:
            del self.command_history[0]

        parts = line.split(maxsplit=1)
        word = parts[0].lower()
        args = parts[1].strip() if len(parts) > 1 else ""
        command = ALIASES.get(word)
        if command is None:
            self.output(f"Unknown command '{word}'. Type 'help' for the command list.")
            return
        try:
            self._handlers[command](args)
        except (ValueError, RuntimeError, OSError) as exc:
            self.output(f"Error: {exc}")
        except Exception:  # Error recovery: keep the simulator alive.
            logger.exception("Unexpected failure running '%s'", line)
            self.output(
                "Unexpected internal error. System state was preserved; "
                "see the log for details."
            )

    def output(self, text):
        """Write text through the configured output function."""
        self.output_func(text)

    def _cmd_start(self, args):
        """Handle the start command: order input and simulated delivery."""
        text = args if args else self.input_func(
            "Enter restaurant_x restaurant_y customer_x customer_y: "
        )
        coords = self.parse_coordinates(text)
        self.output("Processing order...")
        result = self.system.handle_order(coords[:2], coords[2:])
        self.output(self.display.format_route_result(result, self.system.riders))

    def _cmd_status(self, _args):
        """Handle the status command."""
        self.output(self.display.format_status(self.system))

    def _cmd_orders(self, _args):
        """Handle the orders command."""
        self.output(self.display.format_orders(self.system.order_manager))

    def _cmd_riders(self, _args):
        """Handle the riders command."""
        self.output(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, _args):
        """Handle the map command."""
        active = self.system.order_manager.active_orders()
        restaurants = [order.res_pos for order in active]
        customers = [order.cus_pos for order in active]
        self.output(
            self.display.render_map(self.system.riders, restaurants, customers)
        )

    def _cmd_tick(self, args):
        """Handle the tick command: advance simulated time."""
        count = 1
        if args:
            try:
                count = int(args)
            except ValueError:
                raise ValueError(f"tick count '{args}' is not an integer") from None
        if not 1 <= count <= MAX_TICK_STEP:
            raise ValueError(f"tick count must be between 1 and {MAX_TICK_STEP}")
        for _ in range(count):
            self.system.tick()
        self.output(
            f"Advanced {count} tick(s). Now at tick {self.system.current_tick}; "
            f"funds {self.system.funds}; riders {len(self.system.riders)}."
        )

    def _cmd_save(self, args):
        """Handle the save command."""
        path = args or DEFAULT_SAVE_PATH
        self.system.save_state(path)
        self.output(f"State saved to {path}.")

    def _cmd_history(self, _args):
        """Handle the history command."""
        if not self.command_history:
            self.output("No commands yet.")
            return
        lines = [f"{index}: {cmd}" for index, cmd in enumerate(self.command_history, 1)]
        self.output("\n".join(lines))

    def _cmd_help(self, _args):
        """Handle the help command."""
        self.output(HELP_TEXT)

    def _cmd_quit(self, _args):
        """Handle the quit command."""
        self.system.is_running = False
        self.output("Shutting down simulator.")
