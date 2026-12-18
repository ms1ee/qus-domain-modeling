"""Command parsing, validation, history and dispatch for the CLI."""

import logging

import config
import persistence

logger = logging.getLogger(__name__)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant x y, customer x y, 0-800)
  status  (s)          Show funds, riders and their states
  orders  (o)          Show all orders
  riders  (r)          Show every rider status change log
  map     (m)          Show the ASCII map
  tick [n] (t)         Advance simulated time by n ticks (default 1)
  <empty line>         Advance simulated time by one tick
  save                 Save system state to JSON
  history              Show command history
  !! / !n              Repeat last / n-th command in history
  help  (h, ?)         Show this help
  quit  (q) / exit (x) Exit the program"""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system (SystemManager): The simulated system.
        display (DisplayManager): Output renderer.
        command_history (list[str]): Previously entered commands.
        input_func (callable): Function used to prompt for extra input.
        shortcuts (dict): Single-letter shortcut to command name mapping.
    """

    SHORTCUTS = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "n": "start",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    def __init__(self, system, display, input_func=input):
        self.system = system
        self.display = display
        self.command_history = []
        self.input_func = input_func
        self.shortcuts = dict(self.SHORTCUTS)

    # ------------------------------------------------------------------
    # Parsing and validation
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(tokens):
        """Validate four coordinate tokens.

        Args:
            tokens (list[str]): Expected ``[rx, ry, cx, cy]``.

        Returns:
            list[int]: Validated integer coordinates.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), "
                f"got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                number = int(token)
            except (TypeError, ValueError):
                raise ValueError(f"'{token}' is not an integer") from None
            values.append(config.validate_coordinate(number))
        return values

    def _resolve_history(self, text):
        """Expand ``!!`` and ``!n`` history references."""
        if text == "!!":
            if not self.command_history:
                raise ValueError("no previous command in history")
            return self.command_history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.command_history):
                raise ValueError(f"no history entry {index}")
            return self.command_history[index - 1]
        return text

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args):
        """Handle ``start``: submit an order."""
        if not args:
            try:
                line = self.input_func(
                    "Enter restaurant_x restaurant_y customer_x customer_y: ")
            except EOFError:
                return "Order cancelled."
            args = line.split()
        try:
            coords = self.parse_coordinates(args)
        except ValueError as exc:
            return f"Input error: {exc}"
        try:
            result = self.system.submit_order(coords[:2], coords[2:])
        except (ValueError, RuntimeError) as exc:
            return f"Order rejected: {exc}"
        return self.display.render_assignment(result)

    def _cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                return f"Input error: '{args[0]}' is not an integer"
        if not 1 <= count <= 10000:
            return "Input error: tick count must be between 1 and 10000"
        self.system.advance(count)
        return f"Advanced {count} tick(s). Current tick: {self.system.tick}."

    def _cmd_save(self, args):
        """Handle ``save``: persist the state to JSON."""
        path = args[0] if args else config.STATE_FILE
        try:
            persistence.save_state(self.system, path)
        except OSError as exc:
            return f"Save failed: {exc}"
        return f"State saved to {path}."

    def _cmd_history(self):
        """Handle ``history``: list previous commands."""
        if not self.command_history:
            return "History is empty."
        return "\n".join(f"{i}: {cmd}"
                         for i, cmd in enumerate(self.command_history, 1))

    def _cmd_quit(self):
        """Handle ``quit``/``exit``: stop the main loop."""
        self.system.stop()
        return "Goodbye."

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------
    def handle(self, line):
        """Parse and execute one input line.

        Args:
            line (str): Raw text entered by the user.

        Returns:
            str: Text to print (may be empty).
        """
        try:
            text = self._resolve_history(line.strip())
        except ValueError as exc:
            return f"History error: {exc}"

        if text:
            self.command_history.append(text)
        tokens = text.split()
        if not tokens:
            return self._cmd_tick([])

        command = tokens[0].lower()
        args = tokens[1:]
        command = self.shortcuts.get(command, command)

        if command == "start":
            return self._cmd_start(args)
        if command == "status":
            return self.display.render_status()
        if command == "orders":
            return self.display.render_orders()
        if command == "riders":
            return self.display.render_rider_log()
        if command == "map":
            return self.display.render_map()
        if command == "tick":
            return self._cmd_tick(args)
        if command == "save":
            return self._cmd_save(args)
        if command == "history":
            return self._cmd_history()
        if command == "help":
            return HELP_TEXT
        if command in ("quit", "exit"):
            return self._cmd_quit()
        return f"Unknown command '{tokens[0]}'. Type 'help' for commands."
