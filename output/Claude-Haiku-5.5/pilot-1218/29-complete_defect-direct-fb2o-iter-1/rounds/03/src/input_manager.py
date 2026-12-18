"""Command-line interaction: parsing, dispatch, history and error recovery."""

import logging

import globalvar
from grid import MAP_SIZE, ValidationError, node_index, validate_coordinate
from order_model import STATUS_COMPLETED

logger = logging.getLogger(__name__)

DEFAULT_SAVE_PATH = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant x y, customer x y, 0-800).
                       Without arguments you will be prompted for each value.
  status   (s)         Show system funds, riders and their orders.
  orders   (o)         Show all orders with timing and rider details.
  riders   (r)         Show every rider status change log entry.
  map      (m)         Show the ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [path] (w)      Save configuration, riders and orders to JSON.
  history              Show command history. '!!' repeats the last command,
                       '!n' repeats command number n.
  help     (h, ?)      Show this help.
  quit     (q)         Exit.  'exit' (x) also exits.
"""


class InputManager:
    """Parses user commands and dispatches them to the system."""

    ALIASES = {
        "s": "start_status",
        "st": "status",
        "o": "orders",
        "r": "riders",
        "m": "map",
        "t": "tick",
        "w": "save",
        "h": "help",
        "?": "help",
        "q": "quit",
        "x": "exit",
        "hist": "history",
    }
    COORD_LABELS = (
        "restaurant x",
        "restaurant y",
        "customer x",
        "customer y",
    )
    MAX_MANUAL_TICKS = 10000

    def __init__(self, system, display, reader=input, writer=print):
        """Create the input manager.

        Args:
            system: The SystemManager.
            display: The DisplayManager.
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to print output (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self._read = reader
        self._write = writer
        self.history = []
        self._handlers = {
            "start": self.cmd_start,
            "start_status": self.cmd_start,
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

    def run(self):
        """Run the interactive loop until quit or end of input."""
        self._write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            try:
                line = self._read("> ")
            except (EOFError, KeyboardInterrupt):
                self._write("")
                globalvar.set_value("running", False)
                break
            self.handle_line(line)

    @staticmethod
    def parse_coordinates(tokens):
        """Parse four integer coordinates.

        Raises:
            ValidationError: On wrong count, non-integer or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValidationError(
                "start expects 4 integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        labels = InputManager.COORD_LABELS
        for label, token in zip(labels, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValidationError(
                    f"{label} must be an integer, got '{token}'"
                ) from None
            values.append(validate_coordinate(value, label))
        return values

    def handle_line(self, line):
        """Process one raw input line with error recovery."""
        line = (line or "").strip()
        if not line:
            return
        if line.startswith("!"):
            resolved = self._resolve_history(line)
            if resolved is None:
                return
            line = resolved
        self.history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        name = self.ALIASES.get(name, name)
        if name == "start_status":
            name = "start"
        handler = self._handlers.get(name)
        if handler is None:
            self._write(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        try:
            handler(tokens[1:])
        except ValidationError as exc:
            self._write(f"Input error: {exc}")
        except Exception as exc:  # error recovery: keep the session alive
            logger.exception("Command '%s' failed", line)
            self._write(f"Unexpected error: {exc}. System state preserved.")

    def _resolve_history(self, line):
        """Expand '!!' or '!n' into a previous command, or report an error."""
        if line == "!!":
            if not self.history:
                self._write("No command history yet.")
                return None
            return self.history[-1]
        try:
            index = int(line[1:])
        except ValueError:
            self._write(f"Invalid history reference '{line}'.")
            return None
        if not 1 <= index <= len(self.history):
            self._write(f"No history entry {index}.")
            return None
        return self.history[index - 1]

    def _prompt_coordinates(self):
        """Prompt for the four coordinates. Returns None if cancelled."""
        values = []
        for label in self.COORD_LABELS:
            while True:
                raw = self._read(f"  {label} (0-{MAP_SIZE}, or 'cancel'): ").strip()
                if raw.lower() in ("cancel", "c"):
                    return None
                try:
                    value = int(raw)
                    values.append(validate_coordinate(value, label))
                    break
                except ValueError:
                    self._write(f"  {label} must be an integer, try again.")
                except ValidationError as exc:
                    self._write(f"  {exc}. Try again.")
        return values

    @staticmethod
    def _cell_text(position):
        """Return 'cell (i,j) at (x,y)' text for a grid position."""
        i, j = node_index(*position)
        return f"cell ({i},{j}) centre {position}"

    def cmd_start(self, args):
        """Place an order, assign a rider and simulate its delivery."""
        if args:
            coords = self.parse_coordinates(args)
        else:
            coords = self._prompt_coordinates()
            if coords is None:
                self._write("Order entry cancelled.")
                return
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        before = {rider.rider_id for rider in self.system.riders}
        order, new_riders, rider = self.system.place_order(restaurant, customer)
        self._write(f"Order #{order.id} accepted.")
        self._write(f"  Restaurant: {self._cell_text(order.res_pos)}")
        self._write(f"  Customer:   {self._cell_text(order.cus_pos)}")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self._write(f"  New rider(s) recruited: {ids}")
        if rider is not None:
            self._write(
                f"  Assigned to rider #{rider.rider_id} "
                f"(speed {rider.speed} units/tick)"
            )
        else:
            self._write(
                f"  No rider available yet (funds {self.system.funds}); "
                "the order is queued."
            )
        result = self.system.run_until_completed(order)
        if result["rider_id"] is not None and result["rider_id"] not in before:
            self._write(f"  Rider #{result['rider_id']} took this order.")
        self._write(self.display.render_map(self.system.riders, [order], result["path"]))
        self._write(
            self.display.format_route_summary(
                order, result["speed"], result["ticks"]
            )
        )

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self._write(self.display.format_status(self.system.snapshot()))

    def cmd_orders(self, args):
        """Show all orders."""
        self._write(self.display.format_orders(self.system.orders.all_orders))

    def cmd_riders(self, args):
        """Show the event log for every rider."""
        self._write(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the map with riders and active orders."""
        active = [
            order for order in self.system.orders.all_orders
            if order.status != STATUS_COMPLETED
        ]
        self._write(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValidationError("tick count must be an integer") from None
        if not 1 <= count <= self.MAX_MANUAL_TICKS:
            raise ValidationError(
                f"tick count must be between 1 and {self.MAX_MANUAL_TICKS}"
            )
        for _ in range(count):
            self.system.tick()
        self._write(
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick}."
        )

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._write(f"Could not save to {path}: {exc}")
            return
        self._write(f"State saved to {path}.")

    def cmd_history(self, args):
        """List previously entered commands."""
        if not self.history:
            self._write("No command history yet.")
            return
        for index, line in enumerate(self.history, start=1):
            self._write(f"  {index:>3}: {line}")

    def cmd_help(self, args):
        """Show the command help text."""
        self._write(HELP_TEXT)

    def cmd_quit(self, args):
        """Exit the program."""
        globalvar.set_value("running", False)
        self._write("Goodbye.")
