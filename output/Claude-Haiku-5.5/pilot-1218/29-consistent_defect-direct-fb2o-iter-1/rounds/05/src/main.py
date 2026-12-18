"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run from the ``src`` directory:  python main.py
"""

import logging

import globalvar
from constants import STATE_IDLE
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from order_model import ORDER_ASSIGNED
from path_planner import PathPlanner
from system import SystemManager, init_system

CONFIG_PATH = "dispatch_config.json"
STATE_PATH = "dispatch_state.json"
LOG_PATH = "dispatch.log"

BANNER = """\
=====================================================
 Food Delivery Order Dispatch System (8x8 grid)
 Type 'help' for commands. Time advances with 'tick'.
====================================================="""

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [RX RY CX CY]  (s)  Create an order (restaurant, then customer; 0-1000).
                             Assigns the nearest rider; recruits one if needed.
  status               (st) Funds, riders, their state, position and orders.
  orders               (o)  Table of all orders.
  riders               (r)  Status-change history of every rider.
  map                  (m)  ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (sv) Save riders and order history to JSON.
  history              (hist) Show command history.
  help                 (h, ?) Show this help.
  quit / exit          (q, x) Exit the simulator.
History shortcuts: !! repeats the last command, !n repeats history entry n."""

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, reader=input, writer=print):
        """Initialise the system and the interaction components.

        Args:
            reader: Callable used to read input lines.
            writer: Callable used to output text.
        """
        init_system()
        self.system = SystemManager()
        self.system.load_config(CONFIG_PATH)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.input = InputManager(reader)
        self._write = writer
        self._commands = {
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

    def write(self, text=""):
        """Output a line of text.

        Args:
            text: Text to print.
        """
        self._write(text)

    def run(self):
        """Run the main interactive loop until quit or end of input."""
        self.write(BANNER)
        while self.system.is_running:
            try:
                line = self.input.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.write()
                self.system.stop()
                break
            if not line:
                continue
            self.handle_line(line)
        self.write("Simulator stopped. Goodbye.")

    def handle_line(self, line):
        """Process one raw input line, reporting errors without exiting.

        Args:
            line: Raw user input.
        """
        try:
            expanded = self.input.expand(line)
            if expanded != line:
                self.write(f"Re-running: {expanded}")
            self.input.record(expanded)
            command, args = self.input.parse_command(expanded)
            self._commands[command](args)
        except CommandError as exc:
            self.write(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - never let the loop crash
            logger.exception("Unexpected error handling command %r", line)
            self.write("Unexpected internal error; state preserved. "
                       f"See {LOG_PATH} for details.")

    # ----- command handlers -------------------------------------------------

    def cmd_start(self, args):
        """Create an order, assign it, and show the route map.

        Args:
            args: Four coordinate tokens, or none to be prompted.
        """
        if not args:
            args = self.input.read_tokens(
                "Enter restaurant x y and customer x y (0-1000): ")
        coords = self.input.parse_coordinates(args)
        order, rider, added = self.orders.submit_order(coords)

        self.write(f"Order #{order.id} accepted at tick {order.start_time}.")
        self.write(f"  Restaurant grid point: {order.res_pos}   "
                   f"Customer grid point: {order.cus_pos}   "
                   f"Distance: {order.distance}")
        if added:
            new_rider = self.system.riders[-1]
            self.write(f"  New rider #{new_rider.rider_id} recruited "
                       f"(funds now {self.system.funds}).")
        if rider is None:
            self.write("  No rider could be assigned; the order remains pending.")
            return

        self.write(f"  Assigned to rider #{rider.rider_id} "
                   f"(distance to restaurant: {rider.distance_to(order.res_pos)}).")
        stops = []
        for active in rider.active_orders():
            if active.status == ORDER_ASSIGNED:
                stops.append(active.res_pos)
            stops.append(active.cus_pos)
        route = PathPlanner.plan_multi_route(rider.position, stops)
        for line in self.display.render_route_summary(route, rider.speed):
            self.write(line)
        self.write(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.list_orders(),
            route=route))

    def cmd_status(self, args):
        """Show the system snapshot.

        Args:
            args: Unused.
        """
        self.write(self.display.render_status(
            self.system.funds, self.system.riders,
            self.system.check_consistency()))

    def cmd_orders(self, args):
        """Show the order table.

        Args:
            args: Unused.
        """
        self.write(self.display.render_orders(self.orders.list_orders()))

    def cmd_riders(self, args):
        """Show every rider's status-change history.

        Args:
            args: Unused.
        """
        self.write(self.display.render_rider_history(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map.

        Args:
            args: Unused.
        """
        self.write(self.display.render_map(
            riders=self.system.riders, orders=self.orders.list_orders()))

    def cmd_tick(self, args):
        """Advance the simulation.

        Args:
            args: Optional tick count.
        """
        count = self.input.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        busy = sum(1 for rider in self.system.riders if rider.state != STATE_IDLE)
        self.write(f"Advanced {count} tick(s). Current tick: "
                   f"{self.system.tick_count}. Busy riders: {busy}.")

    def cmd_save(self, args):
        """Save state to JSON.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else STATE_PATH
        if self.system.save_state(path):
            self.write(f"State saved to {path}.")
        else:
            self.write(f"Error: could not write {path}.")

    def cmd_history(self, args):
        """Print command history.

        Args:
            args: Unused.
        """
        if not self.input.history:
            self.write("No commands in history.")
            return
        for index, line in enumerate(self.input.history, start=1):
            self.write(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Print the help text.

        Args:
            args: Unused.
        """
        self.write(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Unused.
        """
        self.system.stop()


def main():
    """Configure logging and run the simulator."""
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )
    app = DispatchApp()
    app.run()


if __name__ == "__main__":
    main()
