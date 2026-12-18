"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys

import globalvar
from constants import DATA_PATH, LOG_PATH, STATE_NAMES
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import init_system

logger = logging.getLogger("dispatch.main")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Map is 800x800 (8x8 cells of 100 units)."
)

HELP_TEXT = """Commands:
  start (s) [rx ry cx cy]  Create an order (restaurant then customer, 0-1000)
  status (st)              Show funds, riders and their orders
  orders (o)               Show all order details
  riders (r)               Show every rider status change log
  map (m)                  Show the ASCII map
  tick (t) [n]             Advance the simulation by n ticks (default 1)
  save (sv) [path]         Save system state to a JSON file
  !!                       Repeat the previous command
  help (h, ?)              Show this help
  quit (q) / exit (e)      Exit the program"""


class DispatchApp:
    """Interactive command loop tying together all modules."""

    def __init__(self, input_func=input, output=print):
        """Create the application.

        Args:
            input_func: Callable used to read a line (injectable for tests).
            output: Callable used to print text.
        """
        self.system = init_system()
        self.display = DisplayManager(self.system)
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.input = input_func
        self.out = output

    def run(self):
        """Run the main loop until quit/exit or end of input."""
        self.out(BANNER)
        while self.system.running_state:
            try:
                line = self.input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            if not line or not line.strip():
                continue
            try:
                command, args = self.inputs.parse_line(line)
            except InputError as exc:
                self.out(f"Input error: {exc}")
                continue
            try:
                self.dispatch(command, args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception:  # error recovery: keep the session alive
                logger.exception("Unexpected error while running '%s'", command)
                self.out("Unexpected internal error; state checked and preserved.")
                for issue in self.system.check_consistency():
                    self.out(f"Recovered: {issue}")
        self.out("Goodbye.")

    def dispatch(self, command, args):
        """Route a parsed command to its handler."""
        handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }
        handlers[command](args)

    def _cmd_start(self, args):
        """Create and dispatch an order from coordinates."""
        tokens = args
        if not tokens:
            tokens = self.input(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).replace(",", " ").split()
        values = InputManager.parse_coordinates(tokens)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])

        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]

        self.out(f"Order #{order.id} created.")
        self.out(f"Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        self.out(f"Customer grid point: ({order.customer_x}, {order.customer_y})")
        self.out(f"Distance: {order.distance}")
        self.out(f"New rider added: {'yes' if result['new_rider'] else 'no'}")

        if rider is None:
            self.out("No rider available and funds are insufficient to recruit; order is queued.")
            return

        waypoints = [order.restaurant_pos, order.customer_pos]
        route = self.planner.build_route(rider.position, waypoints)
        length = self.planner.route_length(rider.position, waypoints)
        ticks = self.planner.estimate_ticks(length, rider.speed)
        self.out(
            f"Assigned to rider #{rider.rider_id} (status {STATE_NAMES.get(rider.state)}), "
            f"speed {rider.speed} units/tick, estimated time {ticks} ticks, "
            f"route length {length} units."
        )
        self.out(self.display.render_map(route=route))

    def _cmd_status(self, args):
        """Show the system snapshot."""
        self.out(self.display.render_status())

    def _cmd_orders(self, args):
        """Show all order details."""
        self.out(self.display.render_orders())

    def _cmd_riders(self, args):
        """Show all rider status change logs."""
        self.out(self.display.render_rider_logs())

    def _cmd_map(self, args):
        """Show the ASCII map."""
        self.out(self.display.render_map())

    def _cmd_tick(self, args):
        """Advance the simulation."""
        count = InputManager.parse_positive_int(
            args[0] if args else None, default=1, maximum=10000
        )
        completed = self.system.run_ticks(count)
        self.out(f"Advanced {count} tick(s); current tick is {self.system.current_tick}.")
        for order in completed:
            self.out(
                f"Order #{order.id} delivered at tick {order.completion_time} "
                f"(time taken {order.time_taken}, efficiency {order.efficiency})."
            )
        for issue in self.system.check_consistency():
            self.out(f"Recovered: {issue}")

    def _cmd_save(self, args):
        """Save the system state to JSON."""
        path = args[0] if args else DATA_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.out(f"Could not save state: {exc}")
            return
        self.out(f"State saved to {path}.")

    def _cmd_help(self, args):
        """Show help text."""
        self.out(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.running_state = False


def main():
    """Configure logging and run the application."""
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        DispatchApp().run()
    except Exception:
        logger.exception("Fatal error")
        print("A fatal error occurred. See dispatch.log for details.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
