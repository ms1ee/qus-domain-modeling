"""Command-line parsing, validation and dispatch."""

import importlib
import logging

from config import MAP_SIZE
from order import OrderManager

logger = logging.getLogger(__name__)

PROMPT = "dispatch> "

HELP_TEXT = """Commands (each command advances the simulation by one tick):
  start [rx ry cx cy]  Place an order (restaurant then customer coordinates, 0-800).
                       Prompts for the four values if omitted.
  status (s)           Show system funds, riders, states and assigned orders.
  orders (o)           Show all orders with distance, time taken and rider.
  riders (r)           Show every rider's status-change history.
  map (m)              Show the ASCII map with riders and orders.
  wait [n]             Advance the simulation by n extra ticks (default 1).
  check                Verify system state consistency.
  history (hist)       Show recent commands.
  help (h, ?)          Show this help.
  quit (q, exit)       Exit the program."""


class InputManager:
    """Parses user commands, validates input and dispatches to handlers.

    Attributes:
        system (SystemManager): Simulation controller.
        display (DisplayManager): Rendering helper.
        history (list[str]): Commands entered so far.
    """

    ALIASES = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "h": "help",
        "?": "help",
        "q": "quit",
        "exit": "quit",
        "hist": "history",
        "w": "wait",
    }

    COORD_LABELS = [
        "Restaurant x",
        "Restaurant y",
        "Customer x",
        "Customer y",
    ]

    def __init__(self, system, display, reader=input, writer=print):
        """Create the input manager.

        Args:
            system (SystemManager): Simulation controller.
            display (DisplayManager): Rendering helper.
            reader (callable): Function used to read a line (default input).
            writer (callable): Function used to print output (default print).
        """
        self.system = system
        self.display = display
        self.reader = reader
        self.writer = writer
        self.history = []
        self._commands = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "check": self._cmd_check,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }
        self._setup_readline()

    @staticmethod
    def _setup_readline():
        """Enable line editing and arrow-key command history when available."""
        try:
            importlib.import_module("readline")
        except ImportError:
            logger.debug("readline not available; history editing disabled")

    def _write(self, text):
        """Write output through the configured writer.

        Args:
            text (str): Text to output.
        """
        self.writer(text)

    def run(self):
        """Run the main loop until the user quits or input ends.

        Each iteration reads one command, executes it, and then advances the
        simulation by one tick.
        """
        self._write(HELP_TEXT)
        while self.system.is_running():
            try:
                line = self.reader(PROMPT)
            except EOFError:
                self._write("")
                break
            except KeyboardInterrupt:
                self._write("\nInterrupted. Exiting.")
                break

            line = line.strip()
            if not line:
                continue
            self.history.append(line)

            try:
                keep_going = self.execute(line)
            except ValueError as exc:
                self._write(f"Input error: {exc}")
                keep_going = True
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.exception("Unexpected error while executing %r", line)
                self._write(f"Unexpected error: {exc}. System state is preserved.")
                keep_going = True

            if not keep_going or not self.system.is_running():
                break
            self.system.tick()

    def execute(self, line):
        """Parse and execute one command line.

        Args:
            line (str): Raw command text.

        Returns:
            bool: False if the program should exit, True otherwise.
        """
        normalized = line.replace(",", " ").split()
        if not normalized:
            return True
        name = normalized[0].lower()
        name = self.ALIASES.get(name, name)
        args = normalized[1:]
        handler = self._commands.get(name)
        if handler is None:
            self._write(f"Unknown command '{normalized[0]}'. Type 'help' for the command list.")
            return True
        result = handler(args)
        return result is not False

    @staticmethod
    def _parse_int(token, label):
        """Parse an integer token with a helpful error message.

        Args:
            token (str): Text to parse.
            label (str): Name of the value for error messages.

        Returns:
            int: Parsed value.

        Raises:
            ValueError: If the token is not an integer.
        """
        try:
            return int(token)
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{token}'") from None

    def _read_coordinates(self):
        """Prompt the user for the four order coordinates.

        Returns:
            list[int]: Parsed coordinates.
        """
        values = []
        for label in self.COORD_LABELS:
            text = self.reader(f"  {label} (0-{MAP_SIZE}): ")
            values.append(self._parse_int(text.strip(), label))
        return values

    def _cmd_start(self, args):
        """Handle the 'start' command: create and assign an order.

        Args:
            args (list[str]): Optional four coordinate tokens.
        """
        if not args:
            coords = self._read_coordinates()
        elif len(args) == 4:
            coords = [self._parse_int(tok, label)
                      for tok, label in zip(args, self.COORD_LABELS)]
        else:
            raise ValueError(
                "start expects four integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        coords = OrderManager.validate_coordinates(coords)
        result = self.system.submit_order(coords)
        order = result["order"]
        self._write(f"Order #{order.id} accepted.")
        self._write(f"  Restaurant grid position: {result['restaurant']}")
        self._write(f"  Customer grid position:   {result['customer']}")
        self._write(f"  New rider added: {'yes' if result['new_rider'] else 'no'}")
        self._write(
            f"  Assigned rider: #{result['rider_id']} "
            f"(speed {result['speed']} units/tick)"
        )
        self._write(
            f"  Estimated time to delivery: {result['eta_ticks']} tick(s)"
        )
        self._write("Route map:")
        self._write(self.display.render_map(route=result["route"]))
        return None

    def _cmd_status(self, args):
        """Handle the 'status' command.

        Args:
            args (list[str]): Ignored.
        """
        self._write(self.display.format_status())
        return None

    def _cmd_orders(self, args):
        """Handle the 'orders' command.

        Args:
            args (list[str]): Ignored.
        """
        self._write(self.display.format_orders())
        return None

    def _cmd_riders(self, args):
        """Handle the 'riders' command.

        Args:
            args (list[str]): Ignored.
        """
        self._write(self.display.format_rider_log())
        return None

    def _cmd_map(self, args):
        """Handle the 'map' command.

        Args:
            args (list[str]): Ignored.
        """
        self._write(self.display.render_map())
        return None

    def _cmd_wait(self, args):
        """Handle the 'wait' command: advance time by extra ticks.

        Args:
            args (list[str]): Optional tick count.
        """
        count = 1
        if args:
            count = self._parse_int(args[0], "Tick count")
            if count < 0 or count > 10000:
                raise ValueError("Tick count must be between 0 and 10000")
        self.system.run_ticks(count)
        self._write(f"Advanced {count} tick(s). Current time: t={self.system.current_time()}")
        return None

    def _cmd_check(self, args):
        """Handle the 'check' command: run consistency checks.

        Args:
            args (list[str]): Ignored.
        """
        issues = self.system.check_consistency()
        if not issues:
            self._write("System state is consistent.")
        else:
            self._write("Consistency issues found:")
            for issue in issues:
                self._write(f"  - {issue}")
        return None

    def _cmd_history(self, args):
        """Handle the 'history' command.

        Args:
            args (list[str]): Ignored.
        """
        recent = self.history[-20:]
        if not recent:
            self._write("No commands yet.")
        for index, item in enumerate(recent, start=max(1, len(self.history) - len(recent) + 1)):
            self._write(f"  {index:>4}  {item}")
        return None

    def _cmd_help(self, args):
        """Handle the 'help' command.

        Args:
            args (list[str]): Ignored.
        """
        self._write(HELP_TEXT)
        return None

    def _cmd_quit(self, args):
        """Handle the 'quit' command.

        Args:
            args (list[str]): Ignored.

        Returns:
            bool: False to signal exit.
        """
        self.system.stop()
        self._write("Goodbye.")
        return False
