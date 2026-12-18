"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import sys

from config import get_setting, load_settings
from display_manager import DisplayManager
from grid import CELL_SIZE
from input_manager import InputError, InputManager, parse_coordinates
from order_model import STATUS_REJECTED
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import init_system

logger = logging.getLogger("dispatch")

MAX_STEP_COUNT = 1000

HELP_TEXT = """Commands (shortcuts in parentheses):
  start [rx ry cx cy]  (s)  Create an order; restaurant then customer coordinates (0-800)
  status               (st) Show funds, riders, states and order lists
  orders               (o)  Show all orders with timing and assignment
  riders               (r)  Show the event log of every rider
  map                  (m)  Show the ASCII map with riders and active orders
  step [n]             (t)  Advance the simulation by n ticks (default 1)
  history              (hist) Show previously entered commands
  !!                        Repeat the previous command
  help                 (h, ?) Show this help
  quit / exit          (q, e) Save state and exit
"""


def _cell_text(point):
    """Format a snapped point as its grid cell and centre coordinates."""
    x, y = point
    return f"cell ({x // CELL_SIZE},{y // CELL_SIZE}) centre ({x},{y})"


class DispatchApp:
    """Interactive command loop tying together all modules.

    Attributes:
        system: The :class:`system.SystemManager` instance.
        input: The :class:`input_manager.InputManager` instance.
        display: The :class:`display_manager.DisplayManager` instance.
        planner: The :class:`path_planner.PathPlanner` instance.
    """

    def __init__(self, system, input_manager, display, planner):
        """Wire the application components together.

        Args:
            system: Initialised system manager.
            input_manager: Command reader.
            display: Map and table renderer.
            planner: Route planner used for the ``start`` preview.
        """
        self.system = system
        self.input = input_manager
        self.display = display
        self.planner = planner
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "help": self.cmd_help,
            "history": self.cmd_history,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                command, args = self.input.read_command()
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not command:
                continue
            try:
                self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception:
                logger.exception("Unexpected error while running '%s'", command)
                print("An unexpected error occurred. The state was kept; see the log for details.")
        print("Goodbye.")

    def cmd_start(self, args):
        """Create an order, dispatch it, and print the route preview.

        Args:
            args: Optional four coordinate tokens; prompts when empty.
        """
        values = parse_coordinates(args) if args else self.input.read_order_coordinates()
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        order, rider, new_rider = self.system.accept_order(restaurant, customer)
        if rider is None:
            print("Order rejected: all riders are at capacity and funds are insufficient to recruit.")
            return

        route = self.planner.plan_route((rider.x, rider.y), [order.res_pos, order.cus_pos])
        route = route or []
        distance = self.planner.path_length((rider.x, rider.y), route)
        eta = math.ceil(distance / rider.speed) if rider.speed else 0
        queued_ahead = len(rider.orders) - 1

        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"  Restaurant input {restaurant} -> {_cell_text(order.res_pos)}")
        print(f"  Customer   input {customer} -> {_cell_text(order.cus_pos)}")
        print(f"  Order distance: {order.distance} units")
        if new_rider:
            print(f"  New rider recruited (cost {self.system.recruitment_cost}); funds now {self.system.funds}")
        print(f"  Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick, "
              f"position ({rider.x},{rider.y}))")
        if queued_ahead > 0:
            print(f"  Queued behind {queued_ahead} earlier order(s); ETA shown is for the route only.")
        print(f"  Estimated route: {distance} units, about {eta} tick(s)")
        print(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args):
        """Print the system snapshot.

        Args:
            args: Unused.
        """
        system = self.system
        print(f"Tick: {system.current_tick} | Funds: {system.funds} | "
              f"Riders: {len(system.riders)}/{system.max_riders} | "
              f"Running: {system.is_running}")
        if not system.riders:
            print("  No riders on duty.")
        for current_rider in system.riders:
            order_ids = [order.id for order in current_rider.orders]
            print(f"  Rider #{current_rider.rider_id:<3} pos=({current_rider.x},{current_rider.y}) "
                  f"state={STATE_NAMES[current_rider.state]:<11} "
                  f"orders={len(current_rider.orders)} {order_ids}")
        for issue in system.check_consistency():
            print(f"  WARNING: {issue}")

    def cmd_orders(self, args):
        """Print a table of every order.

        Args:
            args: Unused.
        """
        orders = self.system.order_manager.orders
        if not orders:
            print("No orders yet.")
            return
        print(f"{'ID':>4} {'Start':>6} {'Restaurant':>12} {'Customer':>12} "
              f"{'Dist':>6} {'Time':>6} {'Status':<12} {'Rider':>6}")
        for order in orders:
            time_text = str(order.time_taken) if order.time_taken is not None else "-"
            rider_text = str(order.rider_id) if order.rider_id is not None else "-"
            print(f"{order.id:>4} {order.start_time:>6} {str(order.res_pos):>12} "
                  f"{str(order.cus_pos):>12} {order.distance:>6} {time_text:>6} "
                  f"{order.status:<12} {rider_text:>6}")

    def cmd_riders(self, args):
        """Print every recorded rider status change in time order.

        Args:
            args: Unused.
        """
        events = []
        for current_rider in self.system.riders:
            events.extend(current_rider.log)
        if not events:
            print("No rider events yet.")
            return
        events.sort(key=lambda entry: (entry["tick"], entry["rider_id"]))
        for entry in events:
            order_text = entry["order_id"] if entry["order_id"] is not None else "-"
            print(f"t={entry['tick']:<5} rider #{entry['rider_id']:<3} "
                  f"{entry['event']:<22} order={order_text:<5} at ({entry['x']},{entry['y']})")

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders.

        Args:
            args: Unused.
        """
        active = [order for order in self.system.order_manager.orders
                  if order.status != STATUS_REJECTED and order.is_active()]
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_step(self, args):
        """Advance the simulation clock.

        Args:
            args: Optional tick count.

        Raises:
            InputError: If the count is not an integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError("step count must be an integer.")
            if not 1 <= count <= MAX_STEP_COUNT:
                raise InputError(f"step count must be between 1 and {MAX_STEP_COUNT}.")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s); current tick is {self.system.current_tick}.")

    def cmd_help(self, args):
        """Print the command list.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_history(self, args):
        """Print the command history.

        Args:
            args: Unused.
        """
        if not self.input.command_history:
            print("No commands entered yet.")
            return
        for index, line in enumerate(self.input.command_history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_quit(self, args):
        """Save the state to disk and stop the main loop.

        Args:
            args: Unused.
        """
        path = get_setting("state_file")
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Warning: could not save state: {exc}")
        self.system.is_running = False


def main(argv=None):
    """Start the dispatch simulator.

    Args:
        argv: Unused; reserved for future command-line options.

    Returns:
        Process exit code.
    """
    settings = load_settings()
    try:
        logging.basicConfig(
            filename=settings["log_file"],
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)

    system = init_system()
    app = DispatchApp(system, InputManager(), DisplayManager(), PathPlanner())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
