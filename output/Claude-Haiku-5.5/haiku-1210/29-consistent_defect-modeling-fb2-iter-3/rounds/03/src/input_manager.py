"""Command-line input handling: parsing, validation, history and dispatch.

Supported commands (aliases in parentheses)::

    start (s)     Enter restaurant and customer coordinates
    status (st)   Funds, riders and their active orders
    orders (o)    Details of every order
    riders (r)    Status change log for every rider
    map (m)       ASCII map with riders, restaurants and customers
    tick (t) [n]  Advance the simulation by n ticks (default 1)
    save (w) [f]  Save the system state to a JSON file
    history (hist) Show previously entered commands
    !!            Repeat the previous command
    help (h, ?)   Show help
    quit (q, exit, e) Exit the program
"""

import logging

from display import DisplayManager
from order_model import INPUT_MAX
from path_planner import PathPlanner

try:  # Enables line editing and arrow-key history where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None

logger = logging.getLogger("dispatch.input")

COMMAND_ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "w": "save",
    "hist": "history",
    "h": "help",
    "?": "help",
    "q": "quit",
    "e": "quit",
    "exit": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Create an order (restaurant x y, customer x y, 0-1000)
  status                Show funds, riders and active orders
  orders                Show all order details
  riders                Show every rider status change
  map                   Show the ASCII map
  tick [n]              Advance the simulation by n ticks (default 1)
  save [file]           Save the system state as JSON
  history               Show command history
  !!                    Repeat the last command
  help                  Show this help
  quit | exit           Leave the program"""


class InputManager:
    """Parses and executes user commands against the system.

    Attributes:
        system: The :class:`system.SystemManager` being controlled.
        display: The :class:`display.DisplayManager` used for output.
        command_history: List of commands entered, in order.
    """

    def __init__(self, system, display=None):
        """Create an input manager.

        Args:
            system: A :class:`system.SystemManager` instance.
            display: Optional :class:`display.DisplayManager`.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.command_history = []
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
        }

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def parse_coordinates(text):
        """Parse four integer coordinates from free text.

        Accepts spaces or commas as separators.

        Args:
            text: Input text such as ``"100 200 300 400"``.

        Returns:
            List ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Raises:
            ValueError: On wrong count, non-integer values or values outside
                ``0..INPUT_MAX``.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(
                "expected four integers: restaurant_x restaurant_y "
                "customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer") from None
            if not 0 <= value <= INPUT_MAX:
                raise ValueError(
                    f"coordinate {value} is outside the range 0-{INPUT_MAX}"
                )
            values.append(value)
        return values

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive command loop until the system stops."""
        print("Food Delivery Dispatch Simulator (type 'help' for commands)")
        while self.system.running:
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("unexpected error while executing command")
                print(f"Unexpected error: {exc}. System state preserved.")
        print("Goodbye.")

    def execute(self, line):
        """Parse and run a single command line.

        Args:
            line: Raw text entered by the user.
        """
        stripped = line.strip()
        if not stripped:
            return
        if stripped == "!!":
            if not self.command_history:
                print("No previous command to repeat.")
                return
            stripped = self.command_history[-1]
            print(f"Repeating: {stripped}")
        self.command_history.append(stripped)
        name, *args = stripped.split()
        name = name.lower()
        name = COMMAND_ALIASES.get(name, name)
        handler = self._handlers.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the list.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order from four coordinates and show the assignment."""
        if args:
            text = " ".join(args)
        else:
            text = input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
        rx, ry, cx, cy = self.parse_coordinates(text)
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant grid point: {order.res_pos}")
        print(f"Customer grid point  : {order.cus_pos}")
        print(f"New rider added      : {'yes' if result['new_rider'] else 'no'}")
        rider = result["rider"]
        if rider is None:
            print("No rider available; the order stays pending.")
            return
        start = (rider.x, rider.y)
        route = self.planner.plan_multi(start, [order.res_pos, order.cus_pos])
        distance = self.planner.route_length(start, route)
        ticks = self.planner.estimated_ticks(distance, rider.speed)
        print(
            f"Assigned to rider {rider.rider_id} | speed {rider.speed} "
            f"units/tick | route length {distance} | estimated time {ticks} ticks"
        )
        print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.all_orders(),
                route,
                start=start,
            )
        )

    def cmd_status(self, args):
        """Print the system status snapshot."""
        print(self.display.render_status(self.system))

    def cmd_orders(self, args):
        """Print the details of every order."""
        print(self.display.render_orders(self.system.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Print the status-change history of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Print the ASCII map of riders and active orders."""
        print(
            self.display.render_map(
                self.system.riders,
                self.system.order_manager.active_orders(),
            )
        )

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.run_tick()
        print(f"Advanced {count} tick(s); current tick is {self.system.current_tick}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else self.system.config["state_file"]
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save state to {path}: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Print the command history."""
        if not self.command_history:
            print("No commands entered yet.")
            return
        for index, command in enumerate(self.command_history, start=1):
            print(f"{index:>4}  {command}")

    def cmd_help(self, args):
        """Print the list of available commands."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
