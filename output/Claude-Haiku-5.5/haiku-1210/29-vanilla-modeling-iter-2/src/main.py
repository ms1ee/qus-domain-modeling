"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

Type ``help`` at the prompt for the list of commands.
"""

import logging
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from rider import Rider
from system import init_system, load_config

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Dispatch Simulator ===\n"
    "Type 'help' for commands, 'quit' to exit."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Shortcut: s
  status               Show funds, riders and their orders. Shortcut: st
  orders               Show all orders. Shortcut: o
  riders               Show every rider's status-change log. Shortcut: r
  map                  Show the ASCII map. Shortcut: m
  tick [n]             Advance the simulation by n ticks (default 1). Shortcut: t
  save [path]          Save state to JSON (default dispatch_state.json). Shortcut: sv
  history              Show command history. Shortcut: hist
  !!                   Repeat the previous command
  help                 Show this help. Shortcut: h, ?
  quit / exit          Exit the program. Shortcut: q, e"""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and optional configuration.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system = init_system()
        if config_path:
            try:
                load_config(config_path)
                print(f"Loaded configuration from {config_path}")
            except (OSError, ValueError) as exc:
                print(f"Warning: could not load config ({exc}); using defaults.")
        self.inputs = InputManager()
        self.display = DisplayManager()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args = self.inputs.resolve(line)
                if not command:
                    continue
                handler = self._handlers.get(command)
                if handler is None:
                    print(f"Unknown command '{command}'. Type 'help'.")
                    continue
                handler(args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Unexpected failure while handling command")
                print(f"Unexpected error: {exc}. The system state is preserved.")
        print("Goodbye.")

    def _find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, if any."""
        for rider in self.system.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign and show the route.

        Args:
            args: Four coordinate tokens, or empty to be prompted.
        """
        tokens = args or self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        rx, ry, cx, cy = self.inputs.parse_coordinates(tokens)

        order = self.system.orders.create_order((rx, ry), (cx, cy))
        recruited = self.system.process_pending()

        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        print(f"Customer grid point:   ({order.customer_x}, {order.customer_y})")
        if recruited:
            new_rider = self.system.riders[-1]
            print(f"New rider added: yes (rider #{new_rider.rider_id}, "
                  f"cost {self.system.config.get('recruit_cost', 300)}, "
                  f"funds now {self.system.funds})")
        else:
            print("New rider added: no")

        if order.rider_id is None:
            print("No rider is available yet; the order is queued as pending.")
            return

        rider = self._find_rider(order.rider_id)
        if rider is None:  # pragma: no cover - state consistency guard
            print("Warning: assigned rider could not be found.")
            return
        planner = PathPlanner(speed=rider.speed)
        path = planner.plan_multi(
            (rider.x, rider.y), [order.restaurant_pos, order.customer_pos])
        print(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"Route distance: {path.total_distance:.0f} units, "
              f"estimated time: {path.estimated_ticks} ticks")
        route = [(rider.x, rider.y)] + path.waypoints
        print(self.display.render_map([rider], [order], route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        pending = len(self.system.orders.pending_orders())
        print(self.display.render_status(
            self.system.funds, self.system.current_tick,
            self.system.riders, pending))

    def cmd_orders(self, args: List[str]) -> None:
        """Print every order."""
        print(self.display.render_orders(self.system.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status-change log."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders,
                                      self.system.orders.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1-10000).

        Raises:
            InputError: If the count is not a valid integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"Tick count must be an integer, got '{args[0]}'.")
            if not 1 <= count <= 10000:
                raise InputError("Tick count must be between 1 and 10000.")
        for _ in range(count):
            completed = self.system.tick()
            for order_id in completed:
                print(f"Tick {self.system.current_tick}: order #{order_id} delivered.")
        pending = len(self.system.orders.pending_orders())
        print(f"Now at tick {self.system.current_tick}. Funds: {self.system.funds}. "
              f"Pending orders: {pending}.")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
            print(f"State saved to {path}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the accepted command history."""
        history = self.inputs.command_history
        if not history:
            print("No commands yet.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.shutdown()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = argv[0] if argv else None
    app = DispatchApp(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
