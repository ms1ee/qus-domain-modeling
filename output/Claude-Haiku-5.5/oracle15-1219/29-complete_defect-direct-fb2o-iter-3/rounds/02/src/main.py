"""Command-line entry point for the Food Delivery Order Dispatch simulator."""

import logging
import os
import sys

from config import SETTINGS, STATE_FILE
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, find_best_rider_for_order
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Enter restaurant and customer coordinates (0-800);
                       assigns the nearest rider and simulates the delivery.
  status  (s)          Show system funds, time and every rider's state.
  orders  (o)          Show details for all orders.
  riders  (r)          Show every rider's status-change log.
  map     (m)          Show the ASCII map with riders and active orders.
  help    (h, ?)       Show this help.
  quit    (q), exit (x) Save state and exit.
  !!                   Repeat the last command.
Legend: R rider, S restaurant, C customer, # street, . cell center."""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, read_func=None, write_func=print):
        """Initialize the system and all managers.

        Args:
            read_func: Optional callable used to read input lines.
            write_func: Callable used to print output.
        """
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self._read = read_func or self.inputs.read_line
        self._write = write_func

    # --------------------------------------------------------------- loop
    def run(self):
        """Run the main command loop until the system stops.

        Returns:
            None
        """
        self._write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self._read("dispatch> ")
            except EOFError:
                break
            if not line.strip():
                continue
            try:
                command, args = self.inputs.parse(line)
            except ValueError as exc:
                self._write(f"Error: {exc}")
                continue
            if command is None:
                continue
            try:
                self.dispatch(command, args)
            except ValueError as exc:
                self._write(f"Input error: {exc}")
            except Exception as exc:  # recover and keep the simulator alive
                logger.exception("Unexpected failure in command '%s'", command)
                self._write(f"Unexpected error: {exc}. System state has been checked.")
            for issue in self.system.check_consistency():
                self._write(f"System recovered: {issue}")
        self.shutdown()

    def dispatch(self, command, args):
        """Route a canonical command to its handler.

        Args:
            command: Canonical command name.
            args: Argument tokens.

        Returns:
            None
        """
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        handlers[command](args)

    # ----------------------------------------------------------- commands
    def cmd_start(self, args):
        """Accept an order, assign a rider and simulate the delivery.

        Args:
            args: Optional four coordinate tokens; prompts when empty.

        Returns:
            None
        """
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates(self._read)
        if coords is None:
            self._write("Order entry cancelled.")
            return

        order = self.orders.create_order(coords[:2], coords[2:])
        added = self.system.recruit_if_needed()
        rider = find_best_rider_for_order(order)
        if rider is None:
            self.orders.cancel_order(order)
            self._write("No rider available. Order cancelled; funds may recruit a rider later.")
            return

        self.system.add_funds(SETTINGS["order_fee"])
        self.orders.assign_order(order, rider)
        result = self.system.run_order(order, rider)

        rest_cell = order.restaurant_cell
        cust_cell = order.customer_cell
        self._write(f"Order #{order.id} accepted at tick {order.start_time}.")
        self._write(
            f"Restaurant: input {order.input_restaurant} -> grid cell {rest_cell} "
            f"-> center {order.restaurant_pos}"
        )
        self._write(
            f"Customer:   input {order.input_customer} -> grid cell {cust_cell} "
            f"-> center {order.customer_pos}"
        )
        if added:
            ids = ", ".join(str(i) for i in added)
            self._write(f"New rider(s) recruited: {ids}")
        else:
            self._write("No new rider added.")
        self._write(
            f"Assigned to Rider {rider.rider_id} (speed {rider.speed} units/tick); "
            f"delivered in {result['ticks']} tick(s), distance {order.distance} units."
        )
        self._write("Route map:")
        self._write(
            self.display.render_map(
                riders=[rider],
                orders=[order],
                routes=[result["route"]],
                include_all=True,
            )
        )

    def cmd_status(self, args):
        """Show the system status snapshot.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._write(
            self.display.status_report(
                self.system.funds, self.system.time, self.system.riders
            )
        )

    def cmd_orders(self, args):
        """Show all orders.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._write(self.display.orders_report(self.orders.get_orders()))

    def cmd_riders(self, args):
        """Show every rider's status-change log.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._write(self.display.riders_report(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._write(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.active_orders(),
            )
        )

    def cmd_help(self, args):
        """Show command help.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self._write(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Ignored.

        Returns:
            None
        """
        self.system.stop()

    def shutdown(self):
        """Persist system state and print a farewell message.

        Returns:
            None
        """
        try:
            path = self.system.save_state(STATE_FILE)
            self._write(f"State saved to {path}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self._write(f"Warning: state could not be saved ({exc}).")
        self._write("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (unused, reserved for future options).

    Returns:
        int: Process exit code.
    """
    level = logging.DEBUG if os.environ.get("DISPATCH_DEBUG") else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = DispatchApp()
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
