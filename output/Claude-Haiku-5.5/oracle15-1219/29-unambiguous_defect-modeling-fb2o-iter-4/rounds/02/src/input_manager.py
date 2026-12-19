"""Command-line interface: parsing, validation, history and the command loop."""

import logging

from grid import Grid

logger = logging.getLogger(__name__)

_GRID = Grid()
MAX_TICKS_PER_COMMAND = 1000
DEFAULT_STATE_FILE = "dispatch_state.json"

WELCOME_TEXT = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for commands. Each command advances the simulation by one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant x y, customer x y, 0-800).
                       Prompts for the four numbers if they are omitted.
  status (s)           Show funds, tick and every rider's state and orders.
  orders (o)           Show all orders with timing and assignment details.
  riders (r)           Show every recorded rider status change.
  map (m)              Show the ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file]          Save the system state to a JSON file.
  history (hist)       Show the command history.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.

Shortcuts: '!!' repeats the last command, '!N' repeats history entry N.
Pressing Enter with no command advances the simulation by one tick."""


class InputManager:
    """Parses and executes user commands for the dispatch simulator."""

    ALIASES = {
        "s": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
        "hist": "history",
    }

    COORDINATE_NAMES = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

    def __init__(self, system, display, input_func=None, output_func=None):
        """Create the input manager.

        Args:
            system: The :class:`SystemManager`.
            display: The :class:`DisplayManager`.
            input_func: Optional replacement for ``input``.
            output_func: Optional replacement for ``print``.
        """
        self.system = system
        self.display = display
        self.command_history = []
        self._input = input_func if input_func is not None else input
        self._output = output_func if output_func is not None else print
        self._skip_auto_tick = False
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _say(self, text):
        """Write a line of output."""
        self._output(text)

    def run(self):
        """Run the main loop until the system stops.

        Each iteration reads one command, executes it and then advances the
        simulation by one tick.
        """
        self._say(WELCOME_TEXT)
        while self.system.is_running:
            try:
                raw = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._say("")
                self.system.stop()
                break
            line = self.resolve_line(raw)
            self._skip_auto_tick = False
            if line:
                self.execute(line)
            if self.system.is_running and not self._skip_auto_tick:
                self.system.tick()
        self._say("Simulation stopped.")

    def resolve_line(self, raw):
        """Expand history shortcuts ('!!', '!N') and strip whitespace."""
        text = (raw or "").strip()
        if text == "!!":
            if not self.command_history:
                self._say("No commands in history.")
                return ""
            return self.command_history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._say(f"No history entry {index}.")
            return ""
        return text

    def execute(self, line):
        """Dispatch one command line to its handler.

        Validation and expected errors print a message. Unexpected errors are
        logged, and the loop keeps running.
        """
        parts = line.split()
        name = parts[0].lower()
        name = self.ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self._say(f"Unknown command '{parts[0]}'. Type 'help' for options.")
            return
        self.command_history.append(line)
        try:
            handler(parts[1:])
        except ValueError as exc:
            self._say(f"Input error: {exc}")
        except RuntimeError as exc:
            self._say(f"Cannot process command: {exc}")
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Unexpected error while running '%s'", line)
            self._say(f"Unexpected error: {exc}. System state has been preserved.")

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens: Strings in the order restaurant_x, restaurant_y,
                customer_x, customer_y.

        Returns:
            list[int]: The four validated integers.

        Raises:
            ValueError: If the count is wrong, a token is not an integer, or a
                value is outside 0-800.
        """
        if len(tokens) != 4:
            raise ValueError(
                "expected exactly 4 integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for name, token in zip(self.COORDINATE_NAMES, tokens):
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"{name} must be an integer, got '{token}'") from exc
            if not 0 <= value <= _GRID.map_width:
                raise ValueError(
                    f"{name} must be between 0 and {_GRID.map_width}, got {value}"
                )
            values.append(value)
        return values

    def cmd_start(self, args):
        """Handle 'start': submit an order and show the assignment and route."""
        if not args:
            text = self._input("Enter restaurant_x restaurant_y customer_x customer_y: ")
            args = text.split()
        tokens = " ".join(args).replace(",", " ").split()
        values = self.parse_coordinates(tokens)

        result = self.system.submit_order(*values)
        order = result["order"]
        rider = result["rider"]
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        lines = [
            f"Order #{order.id} accepted at tick {order.start_time}.",
            f"Restaurant (grid center): ({rx}, {ry})",
            f"Customer   (grid center): ({cx}, {cy})",
        ]
        if result["new_rider"]:
            lines.append(
                f"New rider recruited: #{rider.rider_id} (cost {self.system.recruitment_cost})"
            )
        else:
            lines.append("No new rider recruited.")
        lines.extend([
            f"Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"state: {rider.state_name()}, speed: {rider.speed} units/tick",
            f"Route distance: {result['distance']:.1f} units, "
            f"estimated time: {result['eta']} ticks",
            "Route map:",
            self.display.render_map(riders=[rider], orders=[order], route=result["route"]),
            self.display.legend(),
        ])
        self._say("\n".join(lines))

    def cmd_status(self, args):
        """Handle 'status'."""
        self._say(self.display.render_status(self.system))

    def cmd_orders(self, args):
        """Handle 'orders'."""
        self._say(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args):
        """Handle 'riders'."""
        self._say(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Handle 'map'."""
        self._say(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.system.order_manager.active_orders(),
            )
        )
        self._say(self.display.legend())

    def cmd_tick(self, args):
        """Handle 'tick [n]': advance the simulation n ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        self._skip_auto_tick = True
        self._say(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}.")

    def cmd_save(self, args):
        """Handle 'save [file]'."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            written = self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not write '{path}': {exc}") from exc
        self._say(f"System state saved to {written}.")

    def cmd_history(self, args):
        """Handle 'history'."""
        if not self.command_history:
            self._say("No commands in history.")
            return
        lines = [f"{index:>3}  {command}" for index, command in enumerate(self.command_history, 1)]
        self._say("\n".join(lines))

    def cmd_help(self, args):
        """Handle 'help'."""
        self._say(HELP_TEXT)

    def cmd_quit(self, args):
        """Handle 'quit' and 'exit'."""
        self.system.stop()
        self._say("Goodbye.")
