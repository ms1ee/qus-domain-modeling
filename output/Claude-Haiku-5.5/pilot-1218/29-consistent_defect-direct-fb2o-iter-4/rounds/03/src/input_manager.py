"""Command parsing, validation, history and command dispatch."""

import logging

import config
from display import DisplayManager
from order import OrderManager
from order_model import validate_coordinates
from path_planner import PathPlanner
from persistence import save_state
from system import SystemManager

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - Windows without pyreadline
    readline = None

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "start",
    "t": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "h": "help",
    "?": "help",
    "hi": "history",
    "w": "save",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000).
                       Without arguments you are prompted for the coordinates.
  status  (t)          Show funds, riders, states and order lists.
  orders  (o)          Show all orders with timing and distance.
  riders  (r)          Show every rider status change log entry.
  map     (m)          Show the 16x16 ASCII map.
  history (hi)         Show command history.
  save    (w)          Save parameters, riders and orders to JSON.
  help    (h, ?)       Show this help.
  quit    (q), exit (x) Leave the program.
Shortcuts: '!!' repeats the last command, '!n' repeats history entry n.
"""


def _normalise_tokens(raw_tokens):
    """Split tokens on whitespace and commas."""
    return " ".join(raw_tokens).replace(",", " ").split()


class InputManager:
    """Reads user commands, validates them and drives the simulation."""

    def __init__(self, system=None, order_manager=None, display=None,
                 input_func=input, output_func=print):
        """Create the input handler.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_func: Callable used to read a line (injectable for tests).
            output_func: Callable used to print output (injectable for tests).
        """
        self.system = system or SystemManager()
        self.order_manager = order_manager or OrderManager(self.system)
        self.display = display or DisplayManager()
        self.input_func = input_func
        self.output = output_func
        self.history = []
        self._handlers = {
            "start": self.handle_start,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "history": self.handle_history,
            "help": self.handle_help,
            "save": self.handle_save,
            "quit": self.handle_quit,
            "exit": self.handle_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop until quit/exit or end of input."""
        self.output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            if not self.handle_line(line):
                break
        self.system.shutdown()

    def handle_line(self, line):
        """Process a single input line.

        Args:
            line: Raw user input.

        Returns:
            bool: False if the program should exit, True otherwise.
        """
        try:
            expanded = self._expand_history(line)
        except ValueError as exc:
            self.output(f"Error: {exc}")
            return True
        if not expanded:
            return True

        self._remember(expanded)
        tokens = expanded.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            self.output(f"Unknown command '{tokens[0]}'. Type 'help' for the list.")
            return True

        try:
            result = handler(tokens[1:])
        except Exception as exc:  # Error recovery: keep the program alive.
            logger.exception("Command '%s' failed", name)
            self.output(f"Error while running '{name}': {exc}. Attempting recovery...")
            self.system.check_consistency(repair=True)
            return True

        self.system.check_consistency(repair=True)
        return result is not False

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    def _remember(self, line):
        """Append a command to history, respecting the size limit."""
        self.history.append(line)
        if len(self.history) > config.HISTORY_LIMIT:
            del self.history[: len(self.history) - config.HISTORY_LIMIT]

    def _expand_history(self, line):
        """Resolve '!!' and '!n' shortcuts into the original command text."""
        text = (line or "").strip()
        if text == "!!":
            if not self.history:
                raise ValueError("no previous command in history")
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if not 1 <= index <= len(self.history):
                raise ValueError(f"no history entry {index}")
            return self.history[index - 1]
        return text

    # ------------------------------------------------------------------
    # Command handlers (each returns False only to exit)
    # ------------------------------------------------------------------
    def handle_start(self, args):
        """Create an order, dispatch it, simulate delivery and show the route."""
        if args:
            try:
                coords = validate_coordinates(_normalise_tokens(args).split())
            except ValueError as exc:
                self.output(f"Error: {exc}")
                return True
        else:
            coords = self._prompt_coordinates()
            if coords is None:
                self.output("Order cancelled.")
                return True

        order = self.order_manager.create_order(coords)
        self.output(
            f"Order #{order.id} received: restaurant {order.restaurant} "
            f"(cell {_cell_text(order.restaurant)}), customer {order.customer} "
            f"(cell {_cell_text(order.customer)})"
        )

        result = self.order_manager.dispatch(order)
        if result["new_rider"] is not None:
            self.output(
                f"New rider #{result['new_rider'].rider_id} recruited "
                f"(cost {config.RECRUIT_COST}). System funds: {self.system.funds}"
            )

        rider = result["rider"]
        if rider is None:
            self.output(
                f"No rider available. Order #{order.id} stays pending "
                f"(system funds: {self.system.funds})."
            )
            return True

        planned = PathPlanner.plan_order_route(rider.position, order.restaurant, order.customer)
        length = PathPlanner.path_length(planned)
        self.output(
            f"Order #{order.id} assigned to rider #{rider.rider_id} at {rider.position}. "
            f"Planned route length {length} units, speed {rider.speed} units/tick, "
            f"estimated {length / rider.speed:.1f} ticks."
        )

        trail = [rider.position]
        self.output("Simulating delivery...")
        completed = self.order_manager.run_until_complete(
            order, on_tick=lambda: trail.append(rider.position)
        )
        if completed:
            self.output(
                f"Order #{order.id} delivered at tick {order.completed_tick}: "
                f"time taken {order.time_taken} ticks, distance {order.distance} units, "
                f"efficiency {order.efficiency} units/tick."
            )
        else:
            self.output(f"Order #{order.id} did not complete within the tick limit.")
        self.output(self.display.render_route_map(trail, order, rider))

        newly_assigned = self.order_manager.retry_pending()
        if newly_assigned:
            ids = ", ".join(f"#{o.id}" for o in newly_assigned)
            self.output(f"Previously pending orders now assigned: {ids}")
        return True

    def handle_status(self, args):
        """Show the system status snapshot."""
        self.output(self.display.render_status(self.system))
        return True

    def handle_orders(self, args):
        """Show all orders."""
        self.output(self.display.render_orders(self.order_manager.all_orders()))
        return True

    def handle_riders(self, args):
        """Show every rider's status change log."""
        self.output(self.display.render_rider_logs(self.system.riders))
        return True

    def handle_map(self, args):
        """Show the full ASCII map."""
        self.output(self.display.render_map(self.system.riders, self.order_manager.all_orders()))
        return True

    def handle_history(self, args):
        """Show the command history."""
        if not self.history:
            self.output("History is empty.")
            return True
        for index, entry in enumerate(self.history, start=1):
            self.output(f"{index:>4}  {entry}")
        return True

    def handle_help(self, args):
        """Show help text."""
        self.output(HELP_TEXT)
        return True

    def handle_save(self, args):
        """Persist the current state to the state file."""
        try:
            path = save_state(config.STATE_FILE)
            self.output(f"State saved to {path}")
        except OSError as exc:
            self.output(f"Error: could not save state: {exc}")
        return True

    def handle_quit(self, args):
        """Exit the program."""
        self.output("Goodbye.")
        return False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _prompt_coordinates(self):
        """Prompt for four coordinates, retrying on invalid input.

        Returns:
            list[int] | None: Validated coordinates, or None if cancelled.
        """
        self.output(
            "Enter restaurant_x restaurant_y customer_x customer_y "
            f"({config.INPUT_MIN}-{config.INPUT_MAX}), blank to cancel:"
        )
        for _ in range(3):
            try:
                raw = self.input_func("  coords> ")
            except (EOFError, KeyboardInterrupt):
                return None
            if not raw or not raw.strip():
                return None
            tokens = _normalise_tokens([raw]).split()
            try:
                return validate_coordinates(tokens)
            except ValueError as exc:
                self.output(f"Error: {exc}. Try again.")
        self.output("Too many invalid attempts.")
        return None


def _cell_text(point):
    """Return a short description of the grid cell and its centre."""
    from order_model import cell_center, cell_of

    col, row = cell_of(*point)
    cx, cy = cell_center(*point)
    return f"col {col}, row {row}, centre ({cx},{cy})"
