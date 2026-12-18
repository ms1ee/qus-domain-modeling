"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from rider import IDLE
from system import init_system

LOGGER = logging.getLogger("dispatch.main")

BANNER = (
    "Food Delivery Order Dispatch System (8x8 grid, 800x800 units)\n"
    "Type 'help' for commands."
)
HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant and customer coordinates 0-800)
  status               Show funds, riders and active orders
  orders               Show all order details
  riders               Show rider status-change log
  map                  Show the ASCII map
  tick [n]             Advance the simulation by n ticks (default 1)
  run                  Advance until all orders are delivered
  save [path]          Save state to a JSON file (default dispatch_state.json)
  help                 Show this help
  quit / exit          Exit the program
Shortcuts: s=start st=status o=orders r=riders m=map t=tick h=help q=quit !!=repeat"""


class App:
    """Interactive application that wires all components together."""

    def __init__(self, input_func=input, output=print):
        """Create the application and initialise system state.

        Args:
            input_func: Callable used to read user input.
            output: Callable used to print output.
        """
        self.out = output
        self.system = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager(input_func, output)
        self.commands = {
            "help": self.cmd_help,
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until the user quits."""
        self.out(BANNER)
        while self.system.running:
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            name, args = self.inp.parse_command(line)
            if not name:
                continue
            handler = self.commands.get(name)
            if handler is None:
                self.out(f"Unknown command '{name}'. Type 'help' for a list.")
                continue
            try:
                handler(args)
            except Exception as exc:  # Recover and keep the system running.
                LOGGER.exception("Command %s failed", name)
                self.out(f"Error while running '{name}': {exc}. "
                         "System state preserved.")
                self._check_consistency()

    def _check_consistency(self):
        """Report and log any consistency issues found in system state."""
        for issue in self.system.check_consistency():
            LOGGER.warning("Consistency issue: %s", issue)
            self.out(f"Warning: consistency issue: {issue}")

    def _has_active_work(self):
        """Return True if any rider has orders or orders are pending."""
        return any(rider.orders for rider in self.system.riders) or bool(
            self.orders.pending
        )

    def advance(self, count):
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.

        Returns:
            Number of deliveries completed during these ticks.
        """
        completed_before = len(OrderManager.completed_orders())
        for _ in range(count):
            self.system.tick()
            assigned = self.orders.dispatch_pending()
            for order, rider in assigned:
                self.out(f"Tick {self.system.tick_count}: order #{order.id} "
                         f"assigned to rider #{rider.rider_id}")
            self._check_consistency()
            if not self._has_active_work():
                break
        completed = len(OrderManager.completed_orders()) - completed_before
        return completed

    def cmd_help(self, _args):
        """Show the help text."""
        self.out(HELP_TEXT)

    def cmd_start(self, args):
        """Create an order and display assignment information.

        Args:
            args: Optional four coordinate tokens.
        """
        coords = self.inp.read_coordinates(args)
        if coords is None:
            self.out("Order entry cancelled.")
            return
        rx, ry, cx, cy = coords
        try:
            result = self.orders.create_order([rx, ry], [cx, cy])
        except ValueError as exc:
            self.out(f"Invalid order: {exc}")
            return
        order = result["order"]
        rider = result["rider"]
        self.out(f"Order #{order.id} created at tick {order.start_tick}")
        self.out(f"  Restaurant: input ({rx},{ry}) -> grid center "
                 f"{order.restaurant_point}")
        self.out(f"  Customer:   input ({cx},{cy}) -> grid center "
                 f"{order.customer_point}")
        self.out("  New rider recruited: "
                 + ("yes" if result["new_rider"] else "no"))
        if rider is None:
            self.out("  Assigned rider: none available, order is pending.")
            self.out(self.display.render_map(
                riders=self.system.riders, orders=[order]))
            return
        points = self.display.order_route_points(rider.position(), order)
        eta = self.display.eta_ticks(points, rider.speed)
        self.out(f"  Assigned rider: #{rider.rider_id} "
                 f"(state={'idle' if rider.state == IDLE else 'busy'}, "
                 f"orders={len(rider.orders)})")
        self.out(f"  Speed: {rider.speed} units/tick, route length "
                 f"{self.display.route_length(points)} units, "
                 f"estimated {eta} ticks")
        self.out(self.display.render_order_route(rider, order))

    def cmd_status(self, _args):
        """Show the system status snapshot."""
        self.out(self.display.status_report(self.system, self.orders))

    def cmd_orders(self, _args):
        """Show details for all orders."""
        self.out(self.display.orders_report(globalvar.get_value("orders") or []))

    def cmd_riders(self, _args):
        """Show the rider status-change log."""
        self.out(self.display.riders_report(self.system.riders))

    def cmd_map(self, _args):
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(
            riders=self.system.riders, orders=OrderManager.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args: Optional tick count.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.out("Tick count must be an integer.")
                return
        max_ticks = config.get_param("max_run_ticks")
        if not 1 <= count <= max_ticks:
            self.out(f"Tick count must be between 1 and {max_ticks}.")
            return
        completed = self.advance(count)
        self.out(f"Now at tick {self.system.tick_count}; "
                 f"{completed} delivery(ies) completed.")

    def cmd_run(self, _args):
        """Advance until all orders are delivered or the limit is reached."""
        max_ticks = config.get_param("max_run_ticks")
        total = 0
        ticks = 0
        while self._has_active_work() and ticks < max_ticks:
            total += self.advance(1)
            ticks += 1
        if self._has_active_work():
            self.out(f"Stopped after {ticks} ticks; work remains.")
        else:
            self.out(f"All orders finished at tick {self.system.tick_count}; "
                     f"{total} delivery(ies) completed in this run.")

    def cmd_save(self, args):
        """Save the system state to JSON.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else "dispatch_state.json"
        if self.system.save_state(path):
            self.out(f"State saved to {path}.")
        else:
            self.out(f"Could not save state to {path}.")

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def main():
    """Program entry point."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config.load_config("config.json")
    try:
        App().run()
    except Exception as exc:  # Last-resort guard.
        LOGGER.exception("Fatal error")
        print(f"Fatal error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
