"""Input manager: command parsing, shortcuts, history and validation."""

import logging

import config
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer). Prompts if omitted.
  status (s)           Funds, riders, their status and order lists.
  orders (o)           Details of all orders.
  riders (r)           Status change log of every rider.
  map (m)              ASCII map of riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  check (c)            Verify system state consistency.
  save [file]          Save state to a JSON file.
  history (h)          List recent commands. Use !! or !N to rerun.
  help (?)             Show this help.
  quit (q) / exit (x)  Leave the program."""


class CommandError(Exception):
    """Raised for invalid user input or command usage."""


class InputManager:
    """Parses and executes user commands.

    Attributes:
        system (SystemManager): The simulated system.
        display (DisplayManager): Output formatter.
        command_history (list[str]): Executed command lines.
    """

    SHORTCUTS = {
        "n": "start",
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "c": "check",
        "h": "history",
        "?": "help",
        "q": "quit",
        "x": "exit",
    }

    COORD_LABELS = ("Restaurant x", "Restaurant y", "Customer x", "Customer y")

    def __init__(self, system, display, reader=None):
        """Create the input manager.

        Args:
            system (SystemManager): The simulated system.
            display (DisplayManager): Output formatter.
            reader (callable or None): Function used to read prompts, defaults
                to ``input``.
        """
        self.system = system
        self.display = display
        self.command_history = []
        self._reader = reader or input
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "check": self._cmd_check,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def execute(self, raw_line):
        """Parse and run one command line.

        Args:
            raw_line (str): The text entered by the user.

        Returns:
            str: Text to display to the user (may be empty).
        """
        line = (raw_line or "").strip()
        if not line:
            return ""
        if line.startswith("!"):
            try:
                line = self._resolve_history(line)
            except CommandError as exc:
                return "Error: %s" % exc
        self.command_history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = self.SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            return "Unknown command '%s'. Type 'help' for a list of commands." % tokens[0]
        try:
            return handler(tokens[1:])
        except CommandError as exc:
            logger.info("Command rejected: %s", exc)
            return "Error: %s" % exc

    def _resolve_history(self, line):
        """Resolve a history reference (!! or !N).

        Args:
            line (str): History reference.

        Returns:
            str: The referenced command line.

        Raises:
            CommandError: If the reference is invalid.
        """
        if not self.command_history:
            raise CommandError("no commands in history")
        if line == "!!":
            return self.command_history[-1]
        index = line[1:]
        if index.isdigit() and 1 <= int(index) <= len(self.command_history):
            return self.command_history[int(index) - 1]
        raise CommandError("invalid history reference '%s'" % line)

    @staticmethod
    def parse_coordinate(token, label):
        """Validate one coordinate token.

        Args:
            token (str): Raw text.
            label (str): Name used in error messages.

        Returns:
            int: Parsed coordinate.

        Raises:
            CommandError: If the token is not an integer or is out of range.
        """
        try:
            value = int(str(token).strip())
        except ValueError:
            raise CommandError("%s must be an integer, got '%s'" % (label, token))
        low = config.get("coord_min")
        high = config.get("coord_max")
        if not low <= value <= high:
            raise CommandError("%s must be between %d and %d, got %d"
                               % (label, low, high, value))
        return value

    def _cmd_start(self, args):
        """Create an order, assign it and show the planned route.

        Args:
            args (list[str]): Either empty (prompt mode) or four coordinates.

        Returns:
            str: Assignment result and route map.
        """
        if args and len(args) != 4:
            raise CommandError("start expects 4 integers: restaurant_x restaurant_y "
                               "customer_x customer_y")
        if args:
            values = [self.parse_coordinate(tok, label)
                      for tok, label in zip(args, self.COORD_LABELS)]
        else:
            values = [self.parse_coordinate(self._reader("%s (0-%d): " % (label, config.get("coord_max"))), label)
                      for label in self.COORD_LABELS]
        rx, ry, cx, cy = values
        order, rider, new_rider = self.system.submit_order((rx, ry), (cx, cy))
        lines = [
            "Restaurant grid location: (%d, %d)" % (order.restaurant_x, order.restaurant_y),
            "Customer grid location: (%d, %d)" % (order.customer_x, order.customer_y),
            "New rider added: %s" % ("yes" if new_rider else "no"),
        ]
        if rider is None:
            lines.append("Order #%d is pending: no rider is available (funds %s)."
                         % (order.id, self.system.funds))
            return "\n".join(lines)
        lines.append("Order #%d assigned to rider %d (position (%d, %d))."
                     % (order.id, rider.rider_id, rider.x, rider.y))
        planner = PathPlanner()
        path = planner.plan_route((rider.x, rider.y),
                                  [order.res_pos, order.cus_pos])
        lines.append(self.display.format_route(order, rider, path))
        return "\n".join(lines)

    def _cmd_status(self, args):
        """Show the status snapshot.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Status report.
        """
        return self.display.format_status()

    def _cmd_orders(self, args):
        """Show all orders.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Order table.
        """
        return self.display.format_orders()

    def _cmd_riders(self, args):
        """Show rider status change logs.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Rider logs.
        """
        return self.display.format_rider_log()

    def _cmd_map(self, args):
        """Show the ASCII map.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Map rendering.
        """
        return self.display.render_map()

    def _cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args (list[str]): Optional number of ticks.

        Returns:
            str: Confirmation message.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError("tick count must be an integer")
            if not 1 <= count <= config.get("max_ticks_per_command"):
                raise CommandError("tick count must be between 1 and %d"
                                   % config.get("max_ticks_per_command"))
        for _ in range(count):
            self.system.tick()
        return "Advanced %d tick(s); simulated time is now %s." % (
            count, self.system.simulated_time)

    def _cmd_check(self, args):
        """Run the consistency checks.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Result of the checks.
        """
        issues = self.system.check_consistency(repair=False)
        if not issues:
            return "All state checks passed."
        return "Consistency issues found:\n" + "\n".join("  - " + i for i in issues)

    def _cmd_save(self, args):
        """Save the system state to JSON.

        Args:
            args (list[str]): Optional file path.

        Returns:
            str: Confirmation message.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise CommandError("could not save to '%s': %s" % (path, exc))
        return "State saved to %s" % path

    def _cmd_history(self, args):
        """List command history.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Numbered history.
        """
        if not self.command_history:
            return "History is empty."
        return "\n".join("%3d  %s" % (i, cmd)
                         for i, cmd in enumerate(self.command_history, start=1))

    def _cmd_help(self, args):
        """Show help text.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Help text.
        """
        return HELP_TEXT

    def _cmd_quit(self, args):
        """Stop the simulation loop.

        Args:
            args (list[str]): Unused.

        Returns:
            str: Goodbye message.
        """
        self.system.stop()
        return "Exiting dispatch simulator."
