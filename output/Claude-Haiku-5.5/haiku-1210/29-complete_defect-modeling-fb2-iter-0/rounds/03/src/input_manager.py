"""Command parsing, input validation and the interactive command loop."""

import logging

from grid import MAP_SIZE, validate_coordinate
from order_model import Order
from path_planner import PathPlanner

try:  # Enables arrow-key line editing and history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger(__name__)


class InputManager:
    """Handles user commands and dispatches them to the system."""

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
    MAX_TICKS_PER_COMMAND = 1000
    HISTORY_LIMIT = 20
    HELP_TEXT = (
        "Commands:\n"
        "  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800).\n"
        "                       Prompts for the four integers if omitted.\n"
        "  status               Show funds, riders and their states.\n"
        "  orders               Show details for all orders.\n"
        "  riders               Show the status-change records of all riders.\n"
        "  map                  Show the ASCII map with riders and active orders.\n"
        "  tick [n]             Advance simulated time by n ticks (default 1).\n"
        "  history              Show recent commands.\n"
        "  help / ?             Show this help.\n"
        "  quit / exit          Save state and leave.\n"
        "Shortcuts: s, st, o, r, m, t, h, ?, hist, q, x"
    )

    def __init__(self, manager, display, reader=None, writer=None):
        """Create the input manager.

        Args:
            manager: The ``SystemManager`` to operate on.
            display: The ``DisplayManager`` used for rendering.
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to write output (defaults to ``print``).
        """
        self.manager = manager
        self.display = display
        self.command_history = []
        self._reader = reader or input
        self._writer = writer or print
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def _w(self, text=""):
        """Write a line of output."""
        self._writer(text)

    @staticmethod
    def parse_coordinates(text):
        """Parse and validate four integer coordinates.

        Args:
            text: String containing four integers separated by spaces or commas.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer tokens or out-of-range values.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(
                "Expected 4 integer coordinates: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            try:
                values.append(validate_coordinate(value))
            except ValueError:
                raise ValueError(
                    f"Coordinate {value} is out of range 0-{MAP_SIZE}"
                ) from None
        return values

    def run(self):
        """Run the interactive loop until the system stops running."""
        self._w("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        try:
            while self.manager.running_state:
                try:
                    line = self._reader("dispatch> ")
                except (EOFError, KeyboardInterrupt):
                    self._w("")
                    self.manager.running_state = False
                    break
                line = line.strip()
                if not line:
                    continue
                self.command_history.append(line)
                self.process_line(line)
        finally:
            saved = self.manager.save_state()
            if saved:
                self._w(f"State saved to {saved}")

    def process_line(self, line):
        """Execute one command line, reporting errors without crashing."""
        try:
            self.execute(line)
        except (EOFError, KeyboardInterrupt):
            self.manager.running_state = False
        except (ValueError, TypeError) as exc:
            self._w(f"Input error: {exc}")
        except Exception as exc:  # Error recovery: keep the system running.
            logger.exception("Unexpected error while executing '%s'", line)
            self._w(f"Unexpected error: {exc}. System state was preserved.")

    def execute(self, line):
        """Parse a command line and invoke its handler.

        Raises:
            ValueError: If the command is unknown.
        """
        parts = line.split()
        name = parts[0].lower()
        name = self.ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            raise ValueError(f"Unknown command '{parts[0]}'. Type 'help' for commands.")
        handler(parts[1:])

    def _cmd_start(self, args):
        """Place an order, assign a rider and simulate until delivery."""
        if args:
            text = " ".join(args)
        else:
            text = self._reader(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
        rx, ry, cx, cy = self.parse_coordinates(text)
        manager = self.manager
        order, new_riders = manager.submit_order((rx, ry), (cx, cy))

        self._w(
            f"Restaurant input ({rx}, {ry}) -> "
            f"{self.display.describe_cell(rx, ry)}, centre "
            f"({order.restaurant_x}, {order.restaurant_y})"
        )
        self._w(
            f"Customer input ({cx}, {cy}) -> "
            f"{self.display.describe_cell(cx, cy)}, centre "
            f"({order.customer_x}, {order.customer_y})"
        )
        self._w(f"Order #{order.id} created at time {order.start_time}.")
        if new_riders:
            for rider in new_riders:
                self._w(f"New rider recruited: Rider #{rider.rider_id}.")
        else:
            self._w(
                f"No new rider recruited (funds {manager.funds}, "
                f"threshold {manager.config['recruit_threshold']})."
            )

        if order.rider_id is None:
            self._w(
                "No idle rider available; order is queued. "
                "Use 'tick' to advance time."
            )
            return

        rider = manager.get_rider(order.rider_id)
        route = PathPlanner().plan_sequence(
            rider.position, [order.restaurant_pos, order.customer_pos], rider.speed
        )
        self._w(
            f"Assigned to Rider #{rider.rider_id} | speed {rider.speed} units/tick "
            f"| route distance {route.distance} | estimated time "
            f"{route.estimated_time} ticks (excludes queued orders)"
        )
        self._w(
            self.display.render_map(
                riders=[rider],
                orders=[order],
                route=[rider.position] + route.waypoints,
            )
        )

        ticks = manager.run_until_completed(order, self.MAX_TICKS_PER_COMMAND)
        if order.status == Order.COMPLETED:
            self._w(
                f"Order #{order.id} delivered at time {order.completion_time} "
                f"(distance {order.distance}, time taken {order.time_taken} ticks)."
            )
        else:
            self._w(
                f"Order #{order.id} still in progress after {ticks} ticks "
                f"(status: {order.status}). Use 'tick' to continue."
            )

    def _cmd_status(self, args):
        """Show the system status snapshot."""
        self._w(self.display.render_status(self.manager))

    def _cmd_orders(self, args):
        """Show the order table."""
        self._w(self.display.render_orders(self.manager.order_manager.orders))

    def _cmd_riders(self, args):
        """Show rider status-change records."""
        self._w(self.display.render_rider_records(self.manager.riders))

    def _cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.manager.order_manager.orders
                  if o.status != Order.COMPLETED]
        self._w(self.display.render_map(riders=self.manager.riders, orders=active))

    def _cmd_tick(self, args):
        """Advance simulated time by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= self.MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"Tick count must be between 1 and {self.MAX_TICKS_PER_COMMAND}"
            )
        for _ in range(count):
            self.manager.tick()
        self._w(
            f"Advanced {count} tick(s). Time {self.manager.current_time}, "
            f"funds {self.manager.funds}, riders {len(self.manager.riders)}, "
            f"pending orders {len(self.manager.order_manager.pending)}."
        )

    def _cmd_history(self, args):
        """Show recently entered commands."""
        recent = self.command_history[-self.HISTORY_LIMIT:]
        if not recent:
            self._w("No commands yet.")
            return
        for index, line in enumerate(recent, start=1):
            self._w(f"  {index:>2}. {line}")

    def _cmd_help(self, args):
        """Show the command help."""
        self._w(self.HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop; state is saved on exit."""
        self.manager.running_state = False
        self._w("Goodbye.")
