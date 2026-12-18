"""Command-line input handling: parsing, validation, dispatch and history."""

import logging

from display import DisplayManager
from path_planner import MAP_SIZE, PathPlanner
from rider import STATE_NAMES

LOGGER = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "h": "help",
    "?": "help",
    "v": "save",
    "hist": "history",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status (st)          Show funds and rider states
  orders (o)           Show all orders
  riders (r)           Show rider status history
  map (m)              Show the ASCII map
  tick [n] (t)         Advance simulated time by n ticks (default 1)
  save [file] (v)      Save a JSON snapshot (default state.json)
  history              Show command history
  !!                   Repeat the last command
  help (h, ?)          Show this help
  quit (q) / exit (x)  Exit the program"""


def _parse_coordinates(tokens):
    """Parse four integer coordinates within the map range.

    Args:
        tokens: List of four string tokens.

    Returns:
        Tuple ``(restaurant, customer)`` of ``(x, y)`` tuples.

    Raises:
        ValueError: If the count, type or range is invalid.
    """
    if len(tokens) != 4:
        raise ValueError("start needs exactly four integers: "
                         "restaurant_x restaurant_y customer_x customer_y")
    values = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            raise ValueError(f"'{token}' is not an integer")
        if not 0 <= value <= MAP_SIZE:
            raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
        values.append(value)
    return (values[0], values[1]), (values[2], values[3])


class InputManager:
    """Reads user commands and drives the simulator.

    Attributes:
        system: SystemManager instance.
        order_manager: OrderManager instance.
        display: DisplayManager instance.
        command_history: List of raw commands entered by the user.
    """

    def __init__(self, system, order_manager, display=None,
                 input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: Optional DisplayManager (created if omitted).
            input_func: Function used to read lines (injectable for tests).
            output_func: Function used to print output.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display or DisplayManager()
        self.input_func = input_func
        self.output_func = output_func
        self.command_history = []
        self.planner = PathPlanner()
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def _print(self, text=""):
        """Print text through the configured output function."""
        self.output_func(text)

    def run(self):
        """Run the interactive command loop until quit or EOF."""
        self._print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print()
                self.system.running_state = False
                break
            self.handle_line(line)

    def handle_line(self, line):
        """Process a single command line.

        Args:
            line: Raw text entered by the user.
        """
        raw = (line or "").strip()
        if not raw:
            return
        if raw == "!!":
            if not self.command_history:
                self._print("No previous command to repeat.")
                return
            raw = self.command_history[-1]
            self._print(f"Repeating: {raw}")
        self.command_history.append(raw)
        tokens = raw.replace(",", " ").split()
        name = SHORTCUTS.get(tokens[0].lower(), tokens[0].lower())
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return
        try:
            handler(tokens[1:])
        except ValueError as exc:
            self._print(f"Input error: {exc}")
        except RuntimeError as exc:
            self._print(f"Operation failed: {exc}")
        except Exception as exc:  # keep the simulator running
            LOGGER.exception("Unexpected error handling '%s'", raw)
            self._print(f"Unexpected error: {exc}. The system state was preserved.")

    def _cmd_start(self, args):
        """Create an order from coordinates and assign it to a rider."""
        if not args:
            args = self.input_func(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).replace(",", " ").split()
        restaurant, customer = _parse_coordinates(args)
        order = self.order_manager.create_order(restaurant, customer)
        rider_added = self.system.try_recruit(self.order_manager.pending_count())
        rider = self.order_manager.assign_order(order)

        start = rider.position
        stops = [order.restaurant_pos, order.customer_pos]
        route = self.planner.plan_multi(start, stops)
        ticks = self.planner.estimate_ticks(start, route, rider.speed)

        self._print(f"Order #{order.id} created.")
        self._print(f"Restaurant grid corner: {order.restaurant_pos}")
        self._print(f"Customer grid corner: {order.customer_pos}")
        if rider_added is not None:
            self._print(f"New rider added: Yes (Rider {rider_added.rider_id}, "
                        f"funds now {self.system.funds})")
        else:
            self._print("New rider added: No")
        state = STATE_NAMES.get(rider.state, rider.state)
        queued = (" (order queued behind active work)"
                  if rider.active_order_count() > 1 else "")
        self._print(f"Assigned rider: {rider.rider_id} at {rider.position}, "
                    f"state {state}{queued}")
        self._print(self.display.render_route_info(
            start, route, rider.speed, ticks, order))
        self._print(self.display.render_map(
            riders=self.system.riders, orders=[order],
            route=[start] + route))

    def _assign_pending(self):
        """Try to assign every pending order, recruiting riders if needed."""
        for order in self.order_manager.pending_orders():
            added = self.system.try_recruit(self.order_manager.pending_count())
            if added is not None:
                self._print(f"Recruited Rider {added.rider_id} for pending orders.")
            try:
                rider = self.order_manager.assign_order(order)
            except RuntimeError:
                LOGGER.warning("Order %d remains pending", order.id)
                return
            self._print(f"Pending order #{order.id} assigned to Rider {rider.rider_id}.")

    def _cmd_status(self, args):
        """Print the system status snapshot."""
        self._print(self.display.render_status(self.system))

    def _cmd_orders(self, args):
        """Print the table of all orders."""
        self._print(self.display.render_orders(self.order_manager.orders))

    def _cmd_riders(self, args):
        """Print the rider status change history."""
        self._print(self.display.render_history(self.system.riders))

    def _cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.order_manager.orders
                  if o.status != "completed"]
        self._print(self.display.render_map(riders=self.system.riders,
                                            orders=active))

    def _cmd_tick(self, args):
        """Advance simulated time and report completed orders."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        before = {o.id for o in self.order_manager.completed_orders()}
        for _ in range(count):
            self._assign_pending()
            self.system.tick()
        after = self.order_manager.completed_orders()
        new_done = [o for o in after if o.id not in before]
        self._print(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}")
        if new_done:
            for order in new_done:
                self._print(f"  Order #{order.id} delivered by Rider {order.rider_id} "
                            f"(time taken {order.time_taken()} ticks)")
        else:
            self._print("  No orders completed in this period.")

    def _cmd_save(self, args):
        """Save a JSON snapshot of the system state."""
        path = args[0] if args else "state.json"
        self.system.save_state(path, self.order_manager.orders)
        self._print(f"State saved to {path}")

    def _cmd_history(self, args):
        """Print the command history."""
        if not self.command_history:
            self._print("No commands entered yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {command}")

    def _cmd_help(self, args):
        """Print the help text."""
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.running_state = False
        self._print("Goodbye.")
