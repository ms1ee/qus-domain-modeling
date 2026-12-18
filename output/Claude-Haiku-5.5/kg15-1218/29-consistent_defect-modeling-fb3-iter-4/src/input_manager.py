"""Command-line interface: command parsing, validation and dispatch."""

import logging
import re

from order_model import MAP_SIZE

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

MIN_COORD = 0
MAX_COORD = MAP_SIZE
MAX_TICKS_PER_COMMAND = 10000
RUN_TICK_LIMIT = 1000

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer coordinates)
  status (st)          Show funds, riders and their orders
  orders (o)           Show all orders
  riders (r)           Show every rider status change
  map (m)              Show the ASCII street map
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  run [max]            Advance until all orders are completed
  save [path]          Save system state as JSON
  history (hist)       Show command history
  !!  / !n            Repeat the last command / the n-th history entry
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program
Coordinates must be integers in the range 0-800."""


class InputManager:
    """Parse and execute user commands for the simulator.

    Attributes:
        system (SystemManager): The simulated system.
        display (DisplayManager): Report and map renderer.
        command_history (list[str]): Executed command lines.
    """

    def __init__(self, system, display, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system (SystemManager): The simulated system.
            display (DisplayManager): Renderer for reports.
            input_func (callable | None): Replacement for ``input``.
            output_func (callable | None): Replacement for ``print``.
        """
        self.system = system
        self.display = display
        self.input_func = input_func or input
        self.output_func = output_func or print
        self.command_history = []
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _out(self, text=""):
        """Write a line of output."""
        self.output_func(text)

    # ------------------------------------------------------------------ #
    # Parsing and validation
    # ------------------------------------------------------------------ #
    @staticmethod
    def parse_command(line):
        """Split a command line into a canonical name and arguments.

        Returns:
            tuple[str, list[str]]: Command name (lower case) and arguments.
        """
        tokens = line.strip().split()
        if not tokens:
            return "", []
        name = tokens[0].lower()
        return ALIASES.get(name, name), tokens[1:]

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens (list[str]): Expected ``[rx, ry, cx, cy]``.

        Returns:
            list[int]: The four integer coordinates.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant_x restaurant_y "
                f"customer_x customer_y), got {len(tokens)}"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            if not MIN_COORD <= value <= MAX_COORD:
                raise ValueError(
                    f"coordinate {value} out of range {MIN_COORD}-{MAX_COORD}"
                )
            values.append(value)
        return values

    def resolve_history(self, line):
        """Expand ``!!`` and ``!n`` history references.

        Raises:
            ValueError: If the referenced history entry does not exist.
        """
        stripped = line.strip()
        if stripped == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            return self.command_history[-1]
        match = re.fullmatch(r"!(\d+)", stripped)
        if match:
            index = int(match.group(1))
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return line

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def execute(self, line):
        """Execute a single command line.

        Args:
            line (str): Raw command text.

        Raises:
            ValueError: For invalid input (reported to the user).
        """
        name, args = self.parse_command(line)
        handler = self._handlers.get(name)
        if handler is None:
            raise ValueError(f"unknown command '{name}' (type 'help')")
        handler(args)

    def run(self):
        """Run the interactive loop until the user quits or input ends."""
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._out()
                break
            try:
                line = self.resolve_history(line)
                if not line.strip():
                    continue
                self.command_history.append(line.strip())
                self.execute(line)
            except ValueError as exc:
                self._out(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unexpected command failure")
                self._out(f"Unexpected error: {exc}. System state is preserved.")
        self._out("Goodbye.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args):
        """Create an order, assign it and show the rider's route."""
        if not args:
            text = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            args = [t for t in re.split(r"[\s,]+", text.strip()) if t]
        rx, ry, cx, cy = self.parse_coordinates(args)

        riders_before = len(self.system.riders)
        order = self.system.create_order((rx, ry), (cx, cy))
        self.system.dispatch()
        added = len(self.system.riders) - riders_before

        self._out(f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        self._out(f"Customer grid point: ({order.customer_x}, {order.customer_y})")
        if added:
            new_rider = self.system.riders[-1]
            self._out(
                f"New rider added: yes (rider {new_rider.rider_id}, "
                f"funds now {self.system.funds})"
            )
        else:
            self._out("New rider added: no")

        if order.rider_id is None:
            self._out(
                f"Order #{order.id} is pending: no rider available "
                f"(funds={self.system.funds})."
            )
            return

        rider = self.system.get_rider(order.rider_id)
        self._out(f"Order #{order.id} assigned to rider {rider.rider_id}.")
        self._out(self.display.render_route(self.system, rider, order))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self._out(self.display.show_status(self.system))

    def cmd_orders(self, args):
        """Show all orders."""
        self._out(self.display.show_orders(self.system.order_manager.orders))

    def cmd_riders(self, args):
        """Show every rider status change."""
        self._out(self.display.show_rider_history(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map."""
        self._out(self.display.render_map(self.system))

    def _parse_count(self, args, default=1, limit=MAX_TICKS_PER_COMMAND):
        """Parse an optional positive integer argument."""
        if not args:
            return default
        try:
            value = int(args[0])
        except ValueError:
            raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= value <= limit:
            raise ValueError(f"tick count must be between 1 and {limit}")
        return value

    def _report_events(self, events):
        """Print log events produced while advancing time."""
        for rider_id, entry in events:
            order = entry["order_id"] if entry["order_id"] is not None else "-"
            self._out(
                f"  tick {entry['tick']}: rider {rider_id} {entry['event']} "
                f"order #{order} at ({entry['x']},{entry['y']})"
            )

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = self._parse_count(args)
        self.system.dispatch()
        events = self.system.advance(count)
        self._out(f"Advanced {count} tick(s); now at tick {self.system.current_tick}.")
        self._report_events(events)

    def cmd_run(self, args):
        """Advance time until every order is completed (bounded)."""
        limit = self._parse_count(args, default=RUN_TICK_LIMIT, limit=MAX_TICKS_PER_COMMAND)
        steps = 0
        while steps < limit:
            self.system.dispatch()
            if not self.system.has_unfinished_orders():
                break
            events = self.system.advance(1)
            steps += 1
            self._report_events(events)
        if self.system.has_unfinished_orders():
            self._out(f"Stopped after {steps} tick(s) with unfinished orders.")
        else:
            self._out(f"All orders completed after {steps} tick(s).")

    def cmd_save(self, args):
        """Persist the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        self.system.save_state(path)
        self._out(f"System state saved to {path}.")

    def cmd_history(self, args):
        """List previously executed commands."""
        if not self.command_history:
            self._out("History is empty.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self._out(f"{index:4d}  {line}")

    def cmd_help(self, args):
        """Show the command reference."""
        self._out(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.is_running = False
