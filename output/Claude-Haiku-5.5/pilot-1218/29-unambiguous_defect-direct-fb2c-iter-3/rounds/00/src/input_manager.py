"""Command parsing, input validation and the interactive command loop."""

import logging

import config
from order_model import validate_coordinates

logger = logging.getLogger("dispatch")

HELP_TEXT = """\
Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800).
                       Prompts for the four values if omitted.
  status (s)           Show funds, riders and their state/orders.
  orders (o)           Show details of all orders.
  riders (r)           Show every rider status-change record.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file] (w)      Save system state as JSON (default dispatch_state.json).
  history (hist)       Show commands entered this session.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
"""

BANNER = """\
=== Food Delivery Order Dispatch System ===
Type 'help' for commands. Map is 800x800 (8x8 cells of 100 units).
"""


class InputManager:
    """Parses user commands, validates arguments and dispatches handlers.

    Args:
        system: The :class:`system.SystemManager` to operate on.
        display: The :class:`display_manager.DisplayManager` for output.
        input_func: Callable used to read a line (defaults to ``input``).
        output_func: Callable used to print text (defaults to ``print``).
    """

    ALIASES = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
        "hist": "history",
        "st": "start",
    }

    def __init__(self, system, display, input_func=input, output_func=print):
        self.system = system
        self.display = display
        self.input_func = input_func
        self.output_func = output_func
        self.history = []
        self._commands = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def parse_line(self, line):
        """Split a command line into a normalised command and arguments.

        Args:
            line: Raw input text.

        Returns:
            tuple: ``(command, args)``; ``command`` is None for blank input.
        """
        tokens = line.strip().split()
        if not tokens:
            return None, []
        command = tokens[0].lower()
        command = self.ALIASES.get(command, command)
        return command, tokens[1:]

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Sequence of four strings or ints.

        Returns:
            list[int]: Validated coordinates.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        return validate_coordinates(tokens)

    def execute(self, line):
        """Parse and run a single command line.

        Args:
            line: Raw input text.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        command, args = self.parse_line(line)
        if command is None:
            return
        handler = self._commands.get(command)
        if handler is None:
            raise ValueError(f"Unknown command '{command}'. "
                             "Type 'help' for the command list.")
        handler(args)

    def run(self):
        """Run the interactive loop until the system stops or input ends."""
        self._enable_readline()
        self._print(BANNER)
        while self.system.running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                self.system.stop()
                break
            if not line or not line.strip():
                continue
            self.history.append(line.strip())
            try:
                self.execute(line)
            except ValueError as exc:
                self._print(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error while executing '%s'",
                                 line)
                self._print("Unexpected internal error. System state has "
                            "been checked and repaired.")
                self.system.check_consistency()

    # ----- handlers ----------------------------------------------------------

    def _cmd_start(self, args):
        """Place an order and report the assignment and route map."""
        if args:
            tokens = args
        else:
            prompt = ("Enter restaurant_x restaurant_y customer_x "
                      "customer_y: ")
            try:
                tokens = self.input_func(prompt).split()
            except (EOFError, KeyboardInterrupt):
                raise ValueError("Order entry cancelled.") from None
        values = self.parse_coordinates(tokens)
        result = self.system.submit_order(values)
        self._print_start(result)

    def _print_start(self, result):
        """Format the result of an order submission."""
        lines = [
            f"Order #{result['order_id']} received.",
            f"Restaurant (grid): {result['restaurant']}   "
            f"Customer (grid): {result['customer']}",
        ]
        if result["new_rider"]:
            lines.append(f"New rider recruited: Rider {result['rider_id']} "
                         f"(cost {config.RIDER_RECRUIT_COST}).")
        else:
            lines.append("New rider recruited: no.")

        if result["assigned"]:
            lines.append(
                f"Assigned rider: {result['rider_id']} | speed "
                f"{result['speed']} units/tick | route "
                f"{result['distance']} units | estimated time "
                f"{result['estimated_ticks']} ticks")
            lines.append(self.display.render_map(
                self.system.riders, self.system.active_orders(),
                result["route"]))
        else:
            lines.append("No rider available and recruitment is not possible;"
                         " the order is queued as pending.")
        self._print("\n".join(lines))

    def _cmd_status(self, _args):
        """Show the status snapshot."""
        self._print(self.display.status_text(
            self.system.funds, self.system.tick, self.system.riders,
            len(self.system.pending_orders)))

    def _cmd_orders(self, _args):
        """Show all order details."""
        self._print(self.display.orders_text(self.system.all_orders()))

    def _cmd_riders(self, _args):
        """Show every rider status-change record."""
        self._print(self.display.riders_text(self.system.riders))

    def _cmd_tick(self, args):
        """Advance the simulation clock."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"Tick count must be an integer, got "
                                 f"'{args[0]}'.") from None
        if not 1 <= count <= 10000:
            raise ValueError("Tick count must be between 1 and 10000.")
        self.system.tick(count)
        self._print(f"Advanced {count} tick(s). Now at tick "
                    f"{self.system.tick}, funds {self.system.funds}.")
        self._print(self.display.render_map(self.system.riders,
                                            self.system.active_orders()))

    def _cmd_save(self, args):
        """Persist the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"Could not save state to '{path}': {exc}") \
                from None
        self._print(f"System state saved to {path}.")

    def _cmd_history(self, _args):
        """List commands entered this session."""
        if not self.history:
            self._print("No commands entered yet.")
            return
        self._print("\n".join(f"{i:>4}  {cmd}"
                               for i, cmd in enumerate(self.history, 1)))

    def _cmd_help(self, _args):
        """Show the command help."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        self._print("Goodbye.")

    # ----- utilities ---------------------------------------------------------

    def _print(self, text):
        """Write text through the configured output function."""
        self.output_func(text)

    @staticmethod
    def _enable_readline():
        """Enable line editing and arrow-key history where available."""
        try:
            import readline  # pylint: disable=import-outside-toplevel,unused-import
        except ImportError:
            logger.debug("readline unavailable; command history disabled")
