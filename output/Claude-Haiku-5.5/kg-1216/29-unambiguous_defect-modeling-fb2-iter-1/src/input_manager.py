"""Command parsing, validation and the interactive command loop."""

import logging

from config import setting
from grid import MAP_SIZE
from path_planner import PathPlanner

try:  # Enables line editing and up/down history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

LOGGER = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Type 'help' for commands. Each command advances the simulation by one tick."
)

HELP_TEXT = """Commands (shortcuts in brackets):
  start [rx ry cx cy]  (n)  Create an order: restaurant then customer coordinates (0-800).
                            Prompts for values when no arguments are given.
  status               (st) Funds, tick, and every rider's state and orders.
  orders               (o)  Details of all orders.
  riders               (r)  Full status-change log for all riders.
  map                  (m)  ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  history              (h?) Show command history.
  help                 (?)  Show this help.
  quit                 (q)  Save state and exit (also: exit)."""

ALIASES = {
    "start": "start", "new": "start", "n": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "tick": "tick", "t": "tick",
    "history": "history", "hist": "history",
    "help": "help", "?": "help",
    "quit": "quit", "exit": "quit", "q": "quit",
}

COORDINATE_LABELS = ["Restaurant X", "Restaurant Y", "Customer X", "Customer Y"]


def parse_coordinates(tokens):
    """Parse and validate four integer coordinates.

    Args:
        tokens: Sequence of four string tokens.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: With a user-readable message if the input is invalid.
    """
    if len(tokens) != 4:
        raise ValueError("start needs 4 integers: restaurant_x restaurant_y customer_x customer_y")
    values = []
    for label, token in zip(COORDINATE_LABELS, tokens):
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{token}'") from None
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"{label} must be between 0 and {MAP_SIZE}, got {value}")
        values.append(value)
    return values


class InputManager:
    """Reads commands, dispatches them, and advances the simulated clock.

    Attributes:
        system: The :class:`system.SystemManager`.
        display: The :class:`display_manager.DisplayManager`.
        command_history: List of raw command lines entered by the user.
        running: False once the user asked to quit.
    """

    def __init__(self, system, display, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system: The system manager.
            display: The display manager.
            input_func: Optional replacement for :func:`input`.
            output_func: Optional replacement for :func:`print`.
        """
        self.system = system
        self.display = display
        self.command_history = []
        self.running = True
        self._input = input_func or input
        self._output = output_func or print

    def run(self):
        """Run the main loop: read a command, execute it, then advance one tick."""
        self._emit(BANNER)
        while self.running and self.system.is_running:
            prompt = f"[tick {self.system.current_tick}] dispatch> "
            try:
                line = self._input(prompt)
            except (EOFError, KeyboardInterrupt):
                self._emit("")
                self.running = False
                break
            response = self.process_line(line)
            if response:
                self._emit(response)
            if self.running:
                self.system.tick()
        self._shutdown()

    def process_line(self, line):
        """Parse and execute one command line.

        Args:
            line: Raw text entered by the user.

        Returns:
            Text to display, or an empty string.
        """
        text = (line or "").strip()
        if not text:
            return ""
        self.command_history.append(text)
        tokens = text.replace(",", " ").split()
        name = ALIASES.get(tokens[0].lower())
        if name is None:
            return f"Unknown command '{tokens[0]}'. Type 'help' for the command list."
        args = tokens[1:]
        try:
            return self._dispatch(name, args)
        except ValueError as exc:
            return f"Input error: {exc}"
        except Exception as exc:  # Keep the CLI alive and repair state.
            LOGGER.exception("Command '%s' failed", text)
            self.system.recover()
            return f"Internal error: {exc}. System state was checked and recovered."

    def _dispatch(self, name, args):
        """Route a canonical command name to its handler."""
        handlers = {
            "start": self._cmd_start,
            "status": lambda _a: self.display.render_status(),
            "orders": lambda _a: self.display.render_orders(),
            "riders": lambda _a: self.display.render_rider_log(),
            "map": lambda _a: self.display.render_map(),
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": lambda _a: HELP_TEXT,
            "quit": self._cmd_quit,
        }
        return handlers[name](args)

    def _ask_coordinates(self):
        """Prompt the user for the four coordinates one by one."""
        tokens = []
        for label in COORDINATE_LABELS:
            tokens.append(self._input(f"  {label} (0-{MAP_SIZE}): ").strip())
        return tokens

    def _cmd_start(self, args):
        """Create an order, assign it to a rider and show the route."""
        if args:
            tokens = args
        else:
            tokens = self._ask_coordinates()
        values = parse_coordinates(tokens)
        manager = self.system.order_manager
        order = manager.create_order(*values)
        rider, new_rider = manager.assign_order(order)
        if rider is None:
            return (f"Order #{order.id} could not be assigned: no rider is available "
                    f"and no new rider can be recruited (funds {self.system.funds}).")

        planner = PathPlanner(speed=rider.speed)
        route = planner.plan_order(rider.position, order.restaurant_pos, order.customer_pos)
        lines = [
            f"Order #{order.id} created at tick {order.start_time}.",
            f"  Restaurant grid position: ({order.restaurant_x}, {order.restaurant_y})",
            f"  Customer grid position:   ({order.customer_x}, {order.customer_y})",
        ]
        if new_rider:
            lines.append(f"  New rider added: yes (rider #{rider.rider_id}); "
                         f"funds now {self.system.funds}")
        else:
            lines.append("  New rider added: no")
        lines.append(
            f"  Assigned rider: #{rider.rider_id} (state: {rider.state_name}, "
            f"active orders: {len(rider.orders)})")
        lines.append(
            f"  Route from ({rider.x}, {rider.y}): speed {rider.speed} units/tick, "
            f"distance {route.total_distance}, estimated time {route.estimated_time} tick(s)")
        lines.append(self.display.render_map(route.points()))
        return "\n".join(lines)

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count must be an integer, got '{args[0]}'") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.tick()
        return f"Advanced {count} tick(s); now at tick {self.system.current_tick}."

    def _cmd_history(self, _args):
        """Return the numbered command history."""
        if not self.command_history:
            return "No commands yet."
        return "\n".join(f"{index:>4}  {command}"
                         for index, command in enumerate(self.command_history, start=1))

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        self.running = False
        return ""

    def _shutdown(self):
        """Stop the system, save its state and print a farewell."""
        self.system.shutdown()
        path = self.system.save_state(setting("state_file"))
        if path:
            self._emit(f"State saved to {path}.")
        self._emit("Goodbye.")

    def _emit(self, text):
        """Write text through the configured output function."""
        self._output(text)
