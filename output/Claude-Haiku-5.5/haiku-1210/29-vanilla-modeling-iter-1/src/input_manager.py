"""Command parsing, validation, history and the interactive command loop."""

import logging

from path_planner import MAP_INDEX_MAX  # noqa: F401  (kept for symmetry)
from path_planner import DEFAULT_GRID
from order_model import STATUS_COMPLETED

logger = logging.getLogger("dispatch.input")

SHORTCUTS = {
    "n": "start",
    "s": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "check",
    "h": "help",
    "q": "quit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four integers when omitted.
  status               Funds, riders and their states / order lists.
  orders               Details for all orders.
  riders               Status change log for all riders.
  map                  ASCII map with riders, restaurants and customers.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [path]          Save system state to a JSON file.
  check                Run system state consistency checks.
  history              Show recent commands.
  help                 Show this help.
  quit | exit          Leave the program.
Shortcuts: n=start s=status o=orders r=riders m=map t=tick c=check
           h=help q=quit, '!!' repeats the last command.
"""


class InputManager:
    """Reads user commands, validates them and dispatches to handlers."""

    def __init__(self, system, display, reader=None, writer=None):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: DisplayManager instance.
            reader: Callable used to read a line (defaults to ``input``).
            writer: Callable used to print output (defaults to ``print``).
        """
        self.system = system
        self.display = display
        self.command_history = []
        self._reader = reader or input
        self._writer = writer or print
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "check": self.cmd_check,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def write(self, text=""):
        """Print a line of output."""
        self._writer(text)

    def read(self, prompt):
        """Read one line of input."""
        return self._reader(prompt)

    def run(self):
        """Run the interactive command loop until quit or end of input."""
        self.write("Food delivery dispatch simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self.read("> ")
            except (EOFError, KeyboardInterrupt):
                self.write()
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.execute(line)
            except Exception as exc:  # error recovery: keep the loop alive
                logger.debug("Command failed", exc_info=True)
                self.write(f"Error: {exc}. The system state was preserved.")

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line: Raw command text.
        """
        if line == "!!":
            if not self.command_history:
                self.write("No previous command to repeat.")
                return
            line = self.command_history[-1]
        self.command_history.append(line)
        tokens = line.split()
        name = tokens[0].lower()
        args = tokens[1:]
        if name in SHORTCUTS:
            name = SHORTCUTS[name]
        handler = self._handlers.get(name)
        if handler is None:
            self.write(f"Unknown command '{tokens[0]}'. Type 'help' for the command list.")
            return
        handler(args)

    @staticmethod
    def parse_coordinates(tokens):
        """Validate the four order coordinates.

        Args:
            tokens: Strings containing restaurant_x, restaurant_y,
                customer_x, customer_y (commas are treated as spaces).

        Returns:
            list[int]: The four integer coordinates.

        Raises:
            ValueError: On wrong count, non-integer values or out-of-range values.
        """
        cleaned = []
        for token in tokens:
            cleaned.extend(part for part in token.replace(",", " ").split() if part)
        if len(cleaned) != 4:
            raise ValueError(f"expected 4 integers, got {len(cleaned)}")
        values = []
        names = ["restaurant_x", "restaurant_y", "customer_x", "customer_y"]
        for name, token in zip(names, cleaned):
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"{name} must be an integer, got '{token}'") from None
            if not 0 <= value <= DEFAULT_GRID.map_size:
                raise ValueError(
                    f"{name} = {value} is outside the range 0-{DEFAULT_GRID.map_size}")
            values.append(value)
        return values

    def cmd_start(self, args):
        """Create and assign a new order.

        Args:
            args: Optional four coordinates.
        """
        if args:
            tokens = args
        else:
            tokens = self.read("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        try:
            rx, ry, cx, cy = self.parse_coordinates(tokens)
        except ValueError as exc:
            self.write(f"Invalid input: {exc}")
            return

        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        cfg = self.system.config
        self.write(f"Order #{order.id} created.")
        self.write(f"  Restaurant: input ({rx}, {ry}) -> grid center {order.restaurant}")
        self.write(f"  Customer:   input ({cx}, {cy}) -> grid center {order.customer}")
        if result["new_riders"]:
            for new_rider in result["new_riders"]:
                self.write(f"  New rider added: #{new_rider.rider_id} "
                           f"(cost {cfg['recruit_cost']}, funds left {self.system.funds})")
        else:
            self.write("  No new rider was added.")
        if rider is None:
            self.write(f"  No rider available (funds {self.system.funds}); "
                       f"order #{order.id} is pending.")
            return
        waypoints, length, ticks = self.display.plan_route(rider, order)
        self.write(f"  Assigned to rider #{rider.rider_id} "
                   f"(speed {rider.speed} units/tick, state {rider.state_name()}, "
                   f"queued orders {len(rider.orders)})")
        self.write(f"  Planned route: {length} units, about {ticks} ticks "
                   f"(pickup + delivery; queued orders not included)")
        self.write("Route map:")
        self.write(self.display.render_map(
            riders=[rider], orders=[order],
            route_start=rider.position, route=waypoints))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self.write(self.display.status_text())

    def cmd_orders(self, args):
        """Show details for all orders."""
        self.write(self.display.orders_text())

    def cmd_riders(self, args):
        """Show the status change log of all riders."""
        self.write(self.display.riders_text())

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.system.order_manager.all_orders
                  if o.status != STATUS_COMPLETED]
        self.write(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1..10000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.write("Tick count must be an integer.")
                return
            if not 1 <= count <= 10000:
                self.write("Tick count must be between 1 and 10000.")
                return
        for _ in range(count):
            before = {o.id for o in self.system.order_manager.all_orders
                      if o.status == STATUS_COMPLETED}
            now = self.system.tick()
            for order in self.system.order_manager.all_orders:
                if order.status == STATUS_COMPLETED and order.id not in before:
                    self.write(f"Tick {now}: order #{order.id} delivered by rider "
                               f"#{order.rider_id} (time taken {order.time_taken})")
        self.write(f"Simulated time is now tick {self.system.clock.current_tick}.")

    def cmd_save(self, args):
        """Save the system state to JSON.

        Args:
            args: Optional file path (default dispatch_state.json).
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.write(f"Could not save state: {exc}")
            return
        self.write(f"State saved to {path}.")

    def cmd_check(self, args):
        """Run consistency checks and report the result."""
        problems = self.system.check_consistency()
        if not problems:
            self.write("System state is consistent.")
        else:
            self.write("Inconsistencies found:")
            for problem in problems:
                self.write(f"  - {problem}")

    def cmd_history(self, args):
        """Show the most recent commands."""
        if not self.command_history:
            self.write("No commands yet.")
            return
        start = max(0, len(self.command_history) - 20)
        for index in range(start, len(self.command_history)):
            self.write(f"{index + 1:4d}  {self.command_history[index]}")

    def cmd_help(self, args):
        """Show the command help text."""
        self.write(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.running_state = False
        self.write("Goodbye.")
