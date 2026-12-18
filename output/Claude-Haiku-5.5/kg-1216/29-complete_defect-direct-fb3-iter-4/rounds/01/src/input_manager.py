"""Command parsing, input validation and the interactive command loop."""

import logging

import config
from order_model import validate_coordinate

try:  # Command history and line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows fallback
    readline = None

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y, 0-800)
  status               Show funds, riders and their orders
  orders               Show all order details
  riders               Show every rider's status-change log
  map                  Show the 8x8 map with riders and order endpoints
  tick [n]             Advance the simulation by n ticks (default 1)
  save [path]          Save the system state as JSON
  help                 Show this help
  quit / exit          Leave the program
Shortcuts: n=start s=status o=orders r=riders m=map t=tick v=save
           h/?=help q/x=quit/exit  !!=repeat last  !n=repeat history item n
"""

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "v": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


def parse_coordinates(tokens):
    """Validate four integer coordinates typed by the user.

    Args:
        tokens (list[str]): Tokens: restaurant x, y then customer x, y.

    Returns:
        list[int]: Validated coordinates.

    Raises:
        ValueError: If the count is wrong, a token is not an integer, or a
            coordinate is outside 0-800.
    """
    if len(tokens) != 4:
        raise ValueError(
            "expected 4 integers: restaurant x y and customer x y, "
            f"got {len(tokens)} value(s)")
    values = []
    for token in tokens:
        try:
            number = int(token)
        except (TypeError, ValueError):
            raise ValueError(f"'{token}' is not an integer") from None
        try:
            values.append(validate_coordinate(number))
        except (TypeError, ValueError) as exc:
            raise ValueError(str(exc)) from None
    return values


class InputManager:
    """Parses and executes user commands in a loop.

    Attributes:
        system (SystemManager): The system being controlled.
        display (DisplayManager): Renderer for all output.
        history (list[str]): Previously entered commands.
    """

    def __init__(self, system, display, reader=input, writer=print):
        """Create the input manager.

        Args:
            system (SystemManager): System under control.
            display (DisplayManager): Output renderer.
            reader (callable): Function used to read a line of input.
            writer (callable): Function used to print output.
        """
        self.system = system
        self.display = display
        self.reader = reader
        self.writer = writer
        self.history = []
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    @staticmethod
    def parse(line):
        """Split a command line into a command name and arguments.

        Args:
            line (str): Raw input line.

        Returns:
            tuple[str, list[str]]: Lower-cased command and argument tokens.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        return tokens[0].lower(), tokens[1:]

    def _resolve(self, line):
        """Expand history references ('!!', '!n') and return the line."""
        text = line.strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no previous command in history")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history item {index}")
            return self.history[index - 1]
        return text

    def handle(self, line):
        """Process one input line.

        Args:
            line (str): Raw input line.

        Returns:
            bool: False when the program should stop, True otherwise.
        """
        try:
            text = self._resolve(line)
        except ValueError as exc:
            self.writer(f"Error: {exc}")
            return True
        if not text:
            return True
        self.history.append(text)

        command, args = self.parse(text)
        command = SHORTCUTS.get(command, command)
        handler = self.handlers.get(command)
        if handler is None:
            self.writer(f"Unknown command '{command}'. Type 'help'.")
            return True
        try:
            result = handler(args)
        except ValueError as exc:
            self.writer(f"Error: {exc}")
            return True
        except (TypeError, KeyError, RuntimeError) as exc:
            self.writer(f"Error: {exc}")
            logger.exception("Command '%s' failed", command)
            return True
        except Exception:  # noqa: BLE001 - keep the program alive
            logger.exception("Unexpected failure in command '%s'", command)
            self.writer("Internal error; the system state was preserved.")
            return True
        return result is not False

    def run(self):
        """Run the interactive loop until the system stops or input ends."""
        while self.system.running:
            try:
                line = self.reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.writer("")
                self.system.stop()
                break
            if not self.handle(line):
                break

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Place an order and show the assigned rider's route."""
        if not args:
            prompt = ("Enter restaurant x, y and customer x, y "
                      "(0-800, space separated): ")
            args = self.reader(prompt).split()
        values = parse_coordinates(args)
        result = self.system.place_order(values[0:2], values[2:4])
        order = result["order"]
        rider = result["rider"]
        self.writer(f"Order #{order.id} created.")
        self.writer(f"Restaurant grid position : {order.res_pos}")
        self.writer(f"Customer grid position   : {order.cus_pos}")
        if result["new_rider"]:
            self.writer(f"New rider recruited: #{rider.rider_id}"
                        if rider.rider_id == self.system.riders[-1].rider_id
                        else "New rider recruited.")
        self.writer(f"Assigned to rider #{rider.rider_id} "
                    f"(state: {rider.state_name}, "
                    f"position: {rider.position})")
        self.writer(self.display.render_route(
            rider.position, result["route"], order.res_pos, order.cus_pos,
            rider_id=rider.rider_id, speed=rider.speed,
            estimated_ticks=result["estimated_ticks"]))
        self.writer("Use 'tick [n]' to advance time and deliver the order.")

    def cmd_status(self, args):
        """Show the system status snapshot."""
        snapshot = self.system.status_snapshot()
        self.writer(self.display.render_status(snapshot))

    def cmd_orders(self, args):
        """Show details for all orders."""
        self.writer(self.display.render_orders(
            self.system.orders.all_orders()))

    def cmd_riders(self, args):
        """Show the status-change log of all riders."""
        self.writer(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the 8x8 map with riders and active orders."""
        orders = self.system.orders.all_orders()
        self.writer(self.display.render_grid(self.system.riders, orders))

    def cmd_tick(self, args):
        """Advance the simulation by a number of ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= steps <= config.MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and "
                f"{config.MAX_TICKS_PER_COMMAND}")
        self.system.tick(steps)
        completed = len(self.system.orders.completed_orders())
        self.writer(f"Advanced {steps} tick(s). Current tick: "
                    f"{self.system.current_tick}. Completed orders: "
                    f"{completed}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save state: {exc}") from None
        self.writer(f"System state saved to {path}.")

    def cmd_help(self, args):
        """Show the command help text."""
        self.writer(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the program."""
        self.system.stop()
        self.writer("Goodbye.")
        return False
