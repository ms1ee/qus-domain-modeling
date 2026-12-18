"""Input manager: command parsing, validation and the interactive loop."""

import logging
import math

import globalvar
from config import MAP_SIZE
from display import DisplayManager
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_NAMES

try:  # Line editing and arrow-key history where readline is available.
    import readline  # noqa: F401  pylint: disable=unused-import
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "t": "step",
    "h": "help",
    "?": "help",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

COORD_LABELS = ("restaurant_x", "restaurant_y", "customer_x", "customer_y")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (prompts if coordinates are omitted).
                       Shows assigned rider, route map and ETA.
  status               System funds, riders and the current map.
  orders               Table of all orders.
  riders               Status-change history of every rider.
  step [n]             Advance the simulation by n ticks (default 1).
  history              Show command history.
  help                 Show this message.
  quit / exit          Save state and exit.
Shortcuts: s, st, o, r, t, h, q, x, hist, !! (repeat last), !n (repeat n)."""


class InputManager:
    """Parses user commands, validates input and dispatches handlers."""

    PROMPT = "dispatch> "

    def __init__(self, system, order_manager, display, input_func=input,
                 output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_func: Callable used to read a line (default ``input``).
            output_func: Callable used to print text (default ``print``).
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.input_func = input_func
        self.output = output_func
        self.planner = PathPlanner(
            turn_penalty=system.config.get("turn_penalty", 10))
        self.history = []
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "step": self.cmd_step,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the interactive loop until the system stops running."""
        self.output("Food delivery dispatch simulator. "
                    "Type 'help' for commands.")
        while self.system.running:
            try:
                raw = self.input_func(self.PROMPT)
            except (EOFError, KeyboardInterrupt):
                self.output("")
                raw = "quit"
            line = self.resolve_line(raw)
            if not line:
                continue
            self.history.append(line)
            try:
                self.execute(line)
            except Exception as exc:  # pylint: disable=broad-except
                logger.exception("Command failed: %s", line)
                self.output(f"Unexpected error: {exc}. Checking state...")
                for issue in self.system.check_consistency():
                    self.output(f"  - {issue}")
        self.output("Goodbye.")

    def resolve_line(self, raw):
        """Expand history shortcuts (``!!`` and ``!n``).

        Args:
            raw: Raw text typed by the user.

        Returns:
            The command text to execute, or an empty string.
        """
        text = raw.strip()
        if text == "!!":
            if not self.history:
                self.output("No command in history.")
                return ""
            return self.history[-1]
        if text.startswith("!") and text[1:].isdigit():
            index = int(text[1:])
            if 1 <= index <= len(self.history):
                return self.history[index - 1]
            self.output(f"No history entry {index}.")
            return ""
        return text

    def execute(self, line):
        """Parse a command line and call the matching handler.

        Args:
            line: Command text.
        """
        tokens = line.replace(",", " ").split()
        if not tokens:
            return
        name = tokens[0].lower()
        name = COMMAND_ALIASES.get(name, name)
        handler = self.commands.get(name)
        if handler is None:
            self.output(f"Unknown command '{tokens[0]}'. "
                        "Type 'help' for a list of commands.")
            return
        handler(tokens[1:])

    def parse_coordinates(self, args):
        """Parse and validate the four order coordinates.

        Args:
            args: Tokens after the ``start`` keyword. If empty, the user is
                prompted for the values.

        Returns:
            List of four integers ``[rx, ry, cx, cy]``.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        tokens = list(args)
        if not tokens:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = self.input_func(prompt).replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(f"expected 4 integers, got {len(tokens)}")
        values = []
        for label, token in zip(COORD_LABELS, tokens):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(
                    f"{label} must be an integer, got '{token}'") from None
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(
                    f"{label}={value} is outside the range 0-{MAP_SIZE}")
            values.append(value)
        return values

    def build_preview_route(self, rider, order):
        """Build the full route: rider -> restaurant -> customer.

        Args:
            rider: The assigned Rider.
            order: The Order being assigned.

        Returns:
            List of ``(x, y)`` points starting at the rider's position.
        """
        leg_pickup = self.planner.plan_route(rider.position, order.res_pos)
        leg_delivery = self.planner.plan_route(order.res_center,
                                               order.cus_pos)
        return [rider.position] + leg_pickup + leg_delivery

    def cmd_start(self, args):
        """Handle ``start``: place an order and assign a rider.

        Args:
            args: Coordinate tokens (optional).
        """
        try:
            coords = self.parse_coordinates(args)
        except ValueError as exc:
            self.output(f"Input error: {exc}")
            self.output("Usage: start <restaurant_x> <restaurant_y> "
                        "<customer_x> <customer_y>")
            return
        try:
            order = self.order_manager.create_order(coords)
        except ValueError as exc:
            self.output(f"Order rejected: {exc}")
            return

        new_riders = self.system.try_recruit()
        rider = self.order_manager.assign(order)
        if rider is None:
            self.order_manager.cancel(order)
            self.output(
                f"No rider available for order #{order.id}. "
                f"Funds={self.system.funds}; hiring needs "
                f"{self.system.config['recruit_threshold']}. Order cancelled.")
            return
        self._print_assignment(order, rider, new_riders)

    def _print_assignment(self, order, rider, new_riders):
        """Print the assignment summary, ETA and route map.

        Args:
            order: The assigned Order.
            rider: The Rider that received the order.
            new_riders: Riders recruited during this command.
        """
        route = self.build_preview_route(rider, order)
        distance = PathPlanner.route_length(route)
        eta = math.ceil(distance / rider.speed)
        lines = [
            f"Order #{order.id} accepted at tick {self.system.tick_count}.",
            f"Restaurant: position {_fmt(order.res_pos)} -> grid cell "
            f"{_fmt(order.res_cell)}, center {_fmt(order.res_center)}",
            f"Customer:   position {_fmt(order.cus_pos)} -> grid cell "
            f"{_fmt(order.cus_cell)}, center {_fmt(order.cus_center)}",
        ]
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            lines.append(f"New rider added: yes ({ids})")
        else:
            lines.append("New rider added: no")
        lines.append(
            f"Assigned rider: #{rider.rider_id} "
            f"(state {STATE_NAMES[rider.state]}, position "
            f"{_fmt(rider.position)}, speed {rider.speed} units/tick)")
        lines.append(f"Route preview: {distance} units, speed "
                     f"{rider.speed} units/tick, estimated {eta} ticks")
        if len(rider.orders) > 1:
            lines.append("Note: rider has queued orders; ETA excludes "
                         "queue wait time.")
        lines.append("Route map:")
        lines.append(self.display.render_map(riders=[rider], orders=[order],
                                             route=route))
        self.output("\n".join(lines))

    def cmd_status(self, _args):
        """Handle ``status``: print funds, riders and the current map.

        Args:
            _args: Unused.
        """
        riders = self.system.riders
        issues = self.system.check_consistency()
        active = [o for o in self.order_manager.history
                  if o.status not in (Order.STATUS_COMPLETED,
                                      Order.STATUS_CANCELLED)]
        self.output(self.display.format_status(
            self.system.funds, riders, self.system.tick_count, issues))
        self.output("Map:")
        self.output(self.display.render_map(riders=riders, orders=active))

    def cmd_orders(self, _args):
        """Handle ``orders``: print the order table.

        Args:
            _args: Unused.
        """
        self.output(self.display.format_orders(self.order_manager.history))

    def cmd_riders(self, _args):
        """Handle ``riders``: print every rider's status-change history.

        Args:
            _args: Unused.
        """
        self.output(self.display.format_rider_log(self.system.riders))

    def cmd_step(self, args):
        """Handle ``step [n]``: advance the simulation.

        Args:
            args: Optional tick count token (1-1000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.output(f"Input error: '{args[0]}' is not an integer.")
                return
            if not 1 <= count <= 1000:
                self.output("Input error: step count must be 1-1000.")
                return
        events = 0
        for _ in range(count):
            for tick, rider_id, event, order_id in self.system.tick():
                events += 1
                order_text = f"order #{order_id}" if order_id else "no order"
                self.output(f"[tick {tick}] Rider #{rider_id}: "
                            f"{event.replace('_', ' ')} ({order_text})")
        self.output(f"Advanced {count} tick(s); now at tick "
                    f"{self.system.tick_count}; {events} event(s).")

    def cmd_history(self, _args):
        """Handle ``history``: list previously entered commands.

        Args:
            _args: Unused.
        """
        if not self.history:
            self.output("History is empty.")
            return
        for index, entry in enumerate(self.history, start=1):
            self.output(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Handle ``help``: print the command reference.

        Args:
            _args: Unused.
        """
        self.output(HELP_TEXT)

    def cmd_quit(self, _args):
        """Handle ``quit``/``exit``: save state and stop the loop.

        Args:
            _args: Unused.
        """
        self.system.running = False
        path = self.system.config.get("state_file")
        if not path:
            return
        try:
            self.system.save_state(path)
            self.output(f"State saved to {path}.")
        except OSError as exc:
            self.output(f"Warning: could not save state: {exc}")


def _fmt(point):
    """Format a 2-tuple as ``(a,b)``."""
    return f"({point[0]},{point[1]})"


def current_tick():
    """Return the simulated tick stored in globalvar (helper for tests)."""
    return int(globalvar.get_value("tick", 0) or 0)
