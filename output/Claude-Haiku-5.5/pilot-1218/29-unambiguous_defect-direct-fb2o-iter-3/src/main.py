"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import math
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import HELP_TEXT, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

LOG_FILE = "dispatch.log"
CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop that wires all modules together.

    Args:
        reader: Callable for reading input lines (default ``input``).
        writer: Callable for writing output lines (default ``print``).
    """

    def __init__(self, reader=input, writer=print):
        self._out = writer
        init_system()
        self.system = SystemManager()
        try:
            self.system.load_config(CONFIG_FILE)
        except ValueError as exc:
            logger.error("Using default configuration: %s", exc)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.input = InputManager(reader)
        self._handlers = {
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
        """Run the main command loop until the system stops."""
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                command, args = self.input.read_command()
            except (EOFError, KeyboardInterrupt):
                self._out("\nExiting.")
                self._shutdown()
                break
            except ValueError as exc:
                self._out(f"Input error: {exc}")
                continue
            if not command:
                continue
            try:
                self.dispatch(command, args)
            except ValueError as exc:
                self._out(f"Input error: {exc}")
            except (EOFError, KeyboardInterrupt):
                self._out("\nExiting.")
                self._shutdown()
                break
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unexpected failure while running '%s'", command)
                self._out(f"Internal error: {exc}. System state preserved; try again.")

    def dispatch(self, command, args):
        """Route a resolved command name to its handler."""
        if command == "unknown":
            self._out("Unknown command. Type 'help' to see the command list.")
            return
        handler = self._handlers.get(command)
        if handler is None:
            self._out("Unknown command. Type 'help' to see the command list.")
            return
        handler(args)

    def process_order(self, values):
        """Create, recruit for and assign an order.

        Args:
            values: Four validated integer coordinates.

        Returns:
            Dictionary describing the accepted order and its route.

        Raises:
            ValueError: When no rider can be provided for the order.
        """
        order = self.orders.create_order(values)
        try:
            new_rider = self.system.ensure_available_rider()
            rider = self.orders.assign_order(order)
            if rider is None:
                raise ValueError("No rider available: insufficient funds to recruit one")
        except Exception:
            self.orders.discard(order)
            raise

        to_restaurant = self.planner.plan((rider.x, rider.y), order.res_pos)
        to_customer = self.planner.plan(order.res_pos, order.cus_pos)
        route_points = [(rider.x, rider.y)] + to_restaurant
        route_points.append(order.res_pos)
        route_points += to_customer
        distance = (self.planner.path_length((rider.x, rider.y), order.res_pos)
                    + order.distance)
        ticks = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route_points": route_points,
            "distance": distance,
            "ticks": ticks,
        }

    def cmd_start(self, args):
        """Handle ``start``: take order coordinates and assign a rider."""
        if args:
            values = self.input.parse_coordinates(args)
        else:
            line = self.input.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            values = self.input.parse_coordinates(line.split())
        result = self.process_order(values)
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} accepted at tick {order.created_tick}.",
            f"Restaurant (grid): {order.res_pos}   Customer (grid): {order.cus_pos}",
            ("New rider recruited: #%d" % rider.rider_id) if result["new_rider"]
            else "New rider recruited: no",
            f"Assigned rider: #{rider.rider_id}   speed: {rider.speed} units/tick   "
            f"estimated time: {result['ticks']} ticks (distance {result['distance']})",
            "Route map:",
            self.display.render_map(riders=[rider], orders=[order],
                                    route=result["route_points"]),
        ]
        self._out("\n".join(lines))

    def cmd_status(self, _args):
        """Handle ``status``: print funds and every rider's state."""
        self._out(self.display.render_status(
            self.system.funds, self.system.current_tick, self.system.riders()))

    def cmd_orders(self, _args):
        """Handle ``orders``: print all orders."""
        orders = globalvar.get_value("orders", []) or []
        self._out(self.display.render_orders(orders))

    def cmd_riders(self, _args):
        """Handle ``riders``: print every rider's status-change log."""
        self._out(self.display.render_rider_log(self.system.riders()))

    def cmd_map(self, _args):
        """Handle ``map``: print the map with riders and active orders."""
        self._out(self.display.render_map(
            riders=self.system.riders(), orders=self.orders.active_orders()))

    def cmd_tick(self, args):
        """Handle ``tick [n]``: advance the simulation clock."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= steps <= 1000:
            raise ValueError("Tick count must be between 1 and 1000")
        for _ in range(steps):
            self.system.advance_tick()
        self._out(f"Advanced {steps} tick(s). Current tick: {self.system.current_tick}. "
                  f"Funds: {self.system.funds}")

    def cmd_history(self, _args):
        """Handle ``history``: list previously entered commands."""
        if not self.input.history:
            self._out("No command history yet.")
            return
        self._out("\n".join(f"{i:>3}  {cmd}" for i, cmd in enumerate(self.input.history, 1)))

    def cmd_help(self, _args):
        """Handle ``help``: print the command list."""
        self._out(HELP_TEXT)

    def cmd_quit(self, _args):
        """Handle ``quit``/``exit``: save state and stop the loop."""
        self._out("Goodbye.")
        self._shutdown()

    def _shutdown(self):
        """Stop the simulation and persist its state, logging any failure."""
        self.system.stop()
        try:
            self.system.save_state(STATE_FILE)
        except OSError as exc:
            logger.error("Could not save state: %s", exc)


def _configure_logging():
    """Send debug/info logs to a file so the console stays clean."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main():
    """Program entry point."""
    _configure_logging()
    app = DispatchApp()
    app.run()


if __name__ == "__main__":
    main()
