"""Command-line entry point for the Food Delivery Order Dispatch System."""

import logging
import math
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from rider import Rider  # noqa: E402
from system import init_system  # noqa: E402

LOGGER = logging.getLogger("dispatch")
DEFAULT_SAVE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000


class App:
    """Interactive command loop tying all modules together."""

    def __init__(self, input_func=input, output_func=print) -> None:
        """Initialize system state, managers and the input handler."""
        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager(input_func, output_func)
        self._out = output_func
        self.inputs.setup_history()

    def out(self, text: str = "") -> None:
        """Write a line of output."""
        self._out(text)

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        self.out("Food Delivery Order Dispatch System. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_line()
                if not line.strip():
                    continue
                command, args = self.inputs.parse_line(line)
                if command is None:
                    self.out(f"Unknown command '{line.split()[0]}'. Type 'help' for commands.")
                    continue
                self.dispatch(command, args)
            except KeyboardInterrupt:
                self.out("\nInterrupted. Exiting.")
                self.system.stop()
            except (InputError, ValueError) as exc:
                self.out(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                LOGGER.exception("unexpected error")
                self.out("An unexpected error occurred; the system state has been preserved.")
        self.out("Goodbye.")

    def dispatch(self, command: str, args) -> None:
        """Route a canonical command to its handler."""
        handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "help": lambda _a: self.out(self.inputs.help_text()),
            "quit": lambda _a: self.system.stop(),
        }
        handlers[command](args)

    def _cmd_start(self, args) -> None:
        """Create an order from coordinates and assign it to a rider."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords
        order = self.orders.create_order(rx, ry, cx, cy)
        rider, recruited = self.orders.assign_order(order)

        self.out(f"Order #{order.id} created at tick {order.start_time}.")
        self.out(f"Restaurant grid point: {order.res_pos}")
        self.out(f"Customer grid point:   {order.cus_pos}")
        self.out(f"New rider added: {'yes' if recruited else 'no'}")
        if rider is None:
            self.out("No rider available (insufficient funds); order remains pending.")
            return

        start = rider.position
        route = PathPlanner.plan_route(start, [order.res_pos, order.cus_pos])
        length = PathPlanner.route_length(start, route)
        eta = math.ceil(length / rider.speed) if length else 0
        self.out(f"Assigned to rider {rider.rider_id}: speed {rider.speed} units/tick, "
                 f"route length {length}, estimated time {eta} tick(s).")
        expanded = PathPlanner.expand_route(start, route)
        self.out(self.display.render_map(self.system.riders, self.orders.all_orders(), expanded))

    def _cmd_status(self, _args) -> None:
        """Print the system snapshot."""
        self.out(self.display.render_status(self.system))

    def _cmd_orders(self, _args) -> None:
        """Print the order table."""
        self.out(self.display.render_orders(self.orders.all_orders()))

    def _cmd_riders(self, _args) -> None:
        """Print the rider status change log."""
        self.out(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, _args) -> None:
        """Print the ASCII map."""
        self.out(self.display.render_map(self.system.riders, self.orders.all_orders()))

    def _completed_count(self) -> int:
        return sum(1 for o in self.orders.all_orders() if o.status == "completed")

    def _cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
        if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(steps):
            before = self._completed_count()
            self.orders.dispatch_pending()
            tick = self.system.step()
            delivered = self._completed_count() - before
            if delivered:
                self.out(f"Tick {tick}: {delivered} order(s) delivered.")
        self.out(f"Advanced {steps} tick(s); simulated time is now {self.system.tick_count}.")

    def _cmd_save(self, args) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_FILE
        if self.system.save_state(path):
            self.out(f"State saved to {path}.")
        else:
            self.out(f"Could not save state to {path}.")


def main() -> None:
    """Configure logging and start the application."""
    level = logging.DEBUG if "--debug" in sys.argv else logging.WARNING
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    App().run()


if __name__ == "__main__":
    main()
