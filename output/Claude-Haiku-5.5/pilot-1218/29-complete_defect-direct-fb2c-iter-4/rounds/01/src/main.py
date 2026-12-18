"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [config.json]
"""

import logging
import sys
from typing import Optional

from config import load_config
from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputError, InputManager
from persistence import save_state
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start  (g)     Enter 'restaurant_x restaurant_y customer_x customer_y' (0-800)
                 and dispatch the order until it is delivered
  status (st)    Show system funds, riders, their state and orders
  orders (o)     Show all orders with time, distance and rider
  riders (r)     Show every logged rider status change
  map    (m)     Show the ASCII map with riders and active orders
  tick   (t) [n] Advance the simulation by n ticks (default 1)
  history (hist) Show command history; '!!' repeats last, '!n' repeats entry n
  help   (h)     Show this help
  quit   (q/exit) Save the state and exit"""


def setup_logging(config: dict) -> None:
    """Configure file logging according to the configuration."""
    level_name = str(config.get("log_level", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)
    try:
        logging.basicConfig(
            filename=str(config.get("log_file", "dispatch.log")),
            level=level,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class DispatchApp:
    """Interactive application wiring the modules together."""

    def __init__(self, config: dict) -> None:
        """Initialize the system and user interface components.

        Args:
            config: System parameters.
        """
        self.config = config
        self.system: SystemManager = init_system(config)
        self.display = DisplayManager()
        self.inp = InputManager()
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

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        """Run the interactive command loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        print(self.display.status_text(self.system.funds, self.system.riders,
                                       len(self.system.orders.pending_orders()),
                                       self.system.tick_count))
        try:
            while get_value("running", True):
                try:
                    line = self.inp.read_line("dispatch> ")
                except EOFError:
                    set_value("running", False)
                    break
                self.process_line(line)
        except KeyboardInterrupt:
            print("\nInterrupted.")
        finally:
            if save_state(str(self.config.get("state_file",
                                              "dispatch_state.json"))):
                logger.info("state saved on exit")

    def process_line(self, line: str) -> None:
        """Resolve and execute one command line with error recovery.

        Args:
            line: Raw user input.
        """
        try:
            resolved = self.inp.resolve(line)
        except InputError as exc:
            print("Error: %s" % exc)
            return
        if resolved is None:
            return
        command, args = resolved
        try:
            self.handlers[command](args)
        except InputError as exc:
            print("Input error: %s" % exc)
        except ValueError as exc:
            print("Error: %s" % exc)
        except Exception:  # keep the simulator alive on unexpected faults
            logger.exception("unexpected error while running '%s'", command)
            print("An unexpected error occurred; the system state is preserved.")

    # -------------------------------------------------------------- helpers
    def _advance(self, ticks: int) -> None:
        """Advance the simulation by the given number of ticks."""
        for _ in range(ticks):
            self.system.tick()

    def _active_orders(self) -> list:
        """Return orders that are not yet completed."""
        return [o for o in self.system.orders.all_orders()
                if o.status != "completed"]

    # ------------------------------------------------------------- commands
    def cmd_start(self, args) -> None:
        """Create an order, assign it and run it to completion."""
        coords = self.inp.collect_coordinates(args)
        order = self.system.orders.create_order(coords[:2], coords[2:])
        recruited = self.system.try_recruit()
        print("Order #%d created." % order.id)
        print("Restaurant: input (%d,%d) -> grid centre %s"
              % (coords[0], coords[1], order.res_pos))
        print("Customer:   input (%d,%d) -> grid centre %s"
              % (coords[2], coords[3], order.cus_pos))
        print("New rider added: %s" % (
            "yes (rider %d)" % recruited.rider_id if recruited else "no"))

        rider = self.system.orders.submit_order(order)
        if rider is None:
            print("No rider available; the order is queued as pending.")
        else:
            route = rider.route_points()
            print(self.display.render_map(self.system.riders,
                                          self._active_orders(), route))
            print(self.display.route_summary(rider, route))

        limit = int(get_value("max_ticks_per_order", 1000) or 1000)
        ticks = 0
        start_log = len(rider.log) if rider else 0
        while order.status != "completed" and ticks < limit:
            self.system.tick()
            ticks += 1

        if order.status == "completed":
            print("Order #%d delivered in %d ticks by rider %s."
                  % (order.id, order.time_taken(), order.rider_id))
            print("Distance: %d  Efficiency: %s units/tick"
                  % (order.distance, order.efficiency))
            if rider is not None:
                for entry in rider.log[start_log:]:
                    print("  [t=%d] %s (order %s)" % (
                        entry["time"], entry["event"], entry["order_id"]))
        else:
            print("Order #%d is still in progress after %d ticks (status: %s)."
                  % (order.id, ticks, order.status))
        print("Funds: %d  Riders: %d" % (self.system.funds,
                                         len(self.system.riders)))

    def cmd_status(self, args) -> None:
        """Print the system snapshot."""
        print(self.display.status_text(
            self.system.funds, self.system.riders,
            len(self.system.orders.pending_orders()), self.system.tick_count))

    def cmd_orders(self, args) -> None:
        """Print the order table."""
        print(self.display.orders_text(self.system.orders.all_orders()))

    def cmd_riders(self, args) -> None:
        """Print every rider's logged events."""
        print(self.display.riders_text(self.system.riders))

    def cmd_map(self, args) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, self._active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = self.inp.parse_integer(args[0])
        if count < 1 or count > 10000:
            raise InputError("Tick count must be between 1 and 10000.")
        self._advance(count)
        print("Advanced %d tick(s); current tick %d."
              % (count, self.system.tick_count))

    def cmd_history(self, args) -> None:
        """Print the command history."""
        print(self.display.history_text(self.inp.history))

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        set_value("running", False)
        print("Goodbye.")


def main(argv: Optional[list] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments without the program name. The optional
            first argument is the path of a JSON configuration file.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config = load_config(args[0] if args else "config.json")
    setup_logging(config)
    app = DispatchApp(config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
