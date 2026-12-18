"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config_path]``. The main loop reads commands;
time advances through the ``start`` command (until the new order is delivered)
and the ``tick`` command (manual stepping). Each tick is one unit of time.
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import globalvar  # noqa: E402
from config import DEFAULT_CONFIG_PATH, DEFAULT_STATE_PATH  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from path_planner import cell_of  # noqa: E402
from system import init_system  # noqa: E402

LOG_FILE = "dispatch.log"
MAX_MANUAL_TICKS = 1000
logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for the list of commands. Type 'quit' to exit."
)


class Application:
    """Wires the system, display and input managers to the command handlers."""

    def __init__(self, manager, display, inputs, writer=print,
                 state_path=DEFAULT_STATE_PATH):
        """Create the application.

        Args:
            manager: SystemManager instance.
            display: DisplayManager instance.
            inputs: InputManager instance.
            writer: Callable used to print output.
            state_path: File used to save state on exit.
        """
        self.manager = manager
        self.display = display
        self.inputs = inputs
        self.write = writer
        self.state_path = state_path
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until quit or end of input.

        Returns:
            Process exit code (0 on normal exit).
        """
        self.write(WELCOME)
        while globalvar.get_value("running", True):
            try:
                command = self.inputs.next_command()
            except (EOFError, KeyboardInterrupt):
                self.write("\nInput closed. Exiting.")
                globalvar.set_value("running", False)
                break
            if command is None:
                continue
            name, args, raw = command
            handler = self.handlers.get(name)
            if handler is None:
                self.write(f"Unknown command: '{raw}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Command '%s' failed", raw)
                self.write(f"Error while executing '{raw}': {exc}")
                for issue in self.manager.check_consistency():
                    self.write(f"  [recovered] {issue}")
        self.shutdown()
        return 0

    def shutdown(self):
        """Persist parameters, riders and order history."""
        try:
            path = self.manager.save_state(self.state_path)
            self.write(f"State saved to {path}. Goodbye.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self.write(f"Warning: could not save state: {exc}")

    def _riders(self):
        return globalvar.get_value("riders") or []

    def _active_orders(self):
        return list(globalvar.get_value("active_orders") or [])

    def _print_order_events(self, order):
        """Print the rider events that belong to one order."""
        for rider in self._riders():
            if rider.rider_id != order.rider_id:
                continue
            for entry in rider.log:
                if entry["order_id"] == order.id:
                    self.write(f"  tick {entry['tick']:>5}: {entry['event']} "
                               f"at ({entry['x']},{entry['y']})")

    def cmd_start(self, args):
        """Handle ``start``: place an order, show the route, and run until delivered."""
        values = self.inputs.read_coordinates(args)
        if values is None:
            self.write("Order cancelled.")
            return
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        result = self.manager.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        self.write(
            f"Order #{order.id} created. Restaurant: input {restaurant} -> grid cell "
            f"{order.restaurant_cell} (center {order.res_center}). Customer: input "
            f"{customer} -> grid cell {order.customer_cell} (center {order.cus_center})."
        )
        if new_rider is not None:
            self.write(f"New rider #{new_rider.rider_id} recruited "
                       f"(funds now {self.manager.funds}).")
        else:
            self.write("No new rider recruited.")

        if rider is None:
            self.write("No rider is available. The order is queued and will be "
                       "assigned when a rider joins.")
        else:
            self.write(f"Assigned to rider #{rider.rider_id} at "
                       f"({rider.x},{rider.y}).")
            route = rider.plan_for(order)
            self.write(self.display.render_map(self._riders(), self._active_orders(), route))
            self.write(self.display.render_route_summary(route, rider.speed))

        ticks = self.manager.run_until_completed(order)
        if order.status == "completed":
            self.write(
                f"Order #{order.id} delivered by rider #{order.rider_id} at tick "
                f"{order.completed_tick} (ran {ticks} ticks). Distance {order.distance} "
                f"units, time taken {order.time_taken} ticks, efficiency "
                f"{order.efficiency} units/tick."
            )
            self._print_order_events(order)
        else:
            self.write(f"Order #{order.id} is still in progress (status: {order.status}). "
                       "Use 'tick' to advance time or 'status' to inspect it.")

    def cmd_status(self, args):
        """Handle ``status``: print the system snapshot."""
        self.write(self.display.render_status(
            self.manager.funds,
            self._riders(),
            len(globalvar.get_value("pending_orders") or []),
            self.manager.current_tick,
            self._active_orders(),
        ))

    def cmd_orders(self, args):
        """Handle ``orders``: print the order table."""
        self.write(self.display.render_orders(globalvar.get_value("orders") or []))

    def cmd_riders(self, args):
        """Handle ``riders``: print every rider's status-change log."""
        self.write(self.display.render_rider_logs(self._riders()))

    def cmd_map(self, args):
        """Handle ``map``: print the ASCII map."""
        self.write(self.display.render_map(self._riders(), self._active_orders()))

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance simulated time."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                self.write("Usage: tick [count], where count is a positive integer.")
                return
            if not 1 <= steps <= MAX_MANUAL_TICKS:
                self.write(f"Tick count must be between 1 and {MAX_MANUAL_TICKS}.")
                return
        for _ in range(steps):
            for order in self.manager.tick():
                self.write(f"Tick {self.manager.current_tick}: order #{order.id} "
                           f"delivered by rider #{order.rider_id}.")
        self.write(f"Simulation time is now tick {self.manager.current_tick}.")

    def cmd_history(self, args):
        """Handle ``history``: list previously entered commands."""
        if not self.inputs.history:
            self.write("No command history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.write(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Handle ``help``: print the command reference."""
        self.write(self.inputs.help_text())

    def cmd_quit(self, args):
        """Handle ``quit``/``exit``: stop the main loop."""
        globalvar.set_value("running", False)


def setup_logging(path=LOG_FILE):
    """Configure file logging, falling back to warnings on stderr."""
    try:
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main(argv=None):
    """Start the simulator.

    Args:
        argv: Optional list of command-line arguments; the first entry may be
            a path to the JSON configuration file.

    Returns:
        Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    setup_logging()
    config_path = argv[0] if argv else DEFAULT_CONFIG_PATH
    manager = init_system(config_path)
    app = Application(manager, DisplayManager(), InputManager(), print)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
