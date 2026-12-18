"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Each ``tick`` advances the simulated clock by
one unit; riders move, accept orders and complete deliveries on each tick.
"""

import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import DEFAULT_CONFIG_FILE, PARAMS, load_config  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from persistence import save_state  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 1000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)
  status   (s)         Funds, riders and their orders
  orders   (o)         Details of every order
  riders   (r)         Status change log of all riders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  run                  Advance until all orders are completed
  map      (m)         Show the ASCII street map
  save [file]          Save state and parameters to JSON
  history  (hist)      Show command history
  help     (h, ?)      Show this help
  quit     (q, exit)   Leave the program
Shortcut: '!!' repeats the previous command."""


class DispatchApp:
    """Interactive command loop tying all modules together.

    Args:
        input_manager: Optional InputManager (a default one is created).
    """

    def __init__(self, input_manager=None):
        self.inputs = input_manager or InputManager()
        self.last_line = None
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Start the session and process commands until quit."""
        if load_config(DEFAULT_CONFIG_FILE):
            print(f"Loaded configuration from {DEFAULT_CONFIG_FILE}.")
        init_system()
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while SystemManager.is_running():
            line = self.inputs.read_command()
            if not line:
                continue
            try:
                self.execute(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # recover and keep the session alive
                logging.getLogger("dispatch").exception("Command failed")
                print(f"Unexpected error: {exc}. State has been preserved.")
            for issue in SystemManager.check_consistency(repair=True):
                print(f"[repaired] {issue}")
        print("Goodbye.")

    def execute(self, line):
        """Parse and dispatch a single command line."""
        if line == "!!":
            if self.last_line is None:
                print("No previous command to repeat.")
                return
            line = self.last_line
        name, args = self.inputs.split(line)
        command = self.inputs.resolve(name)
        if command is None:
            print(f"Unknown command '{name}'. Type 'help' for commands.")
            return
        self.inputs.record(line)
        self.last_line = line
        self.handlers[command](args)

    def _advance(self):
        """Run one simulation tick: retry pending orders, then move riders."""
        OrderManager.retry_pending()
        SystemManager.advance_tick()

    def _summary(self):
        """Return a one-line progress summary."""
        return (f"Time {SystemManager.current_time()} | active orders "
                f"{len(OrderManager.active_orders())} | completed "
                f"{len(OrderManager.completed_orders())}")

    def cmd_start(self, args):
        """Input an order, assign a rider and show the planned route."""
        tokens = list(args)
        if len(tokens) != 4:
            if tokens:
                print("Please provide exactly 4 integers, or none to be "
                      "prompted.")
                return
            line = self.inputs.read_command(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            tokens = line.split()
        values = InputManager.validate_coordinates(
            InputManager.parse_integers(tokens))

        order, rider, new_rider = OrderManager.submit(values)
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        print(f"Order #{order.id} created.")
        print(f"  Restaurant: ({rx}, {ry}) grid node "
              f"({rx // PARAMS['cell_size']}, {ry // PARAMS['cell_size']})")
        print(f"  Customer:   ({cx}, {cy}) grid node "
              f"({cx // PARAMS['cell_size']}, {cy // PARAMS['cell_size']})")
        if new_rider:
            new_id = SystemManager.riders()[-1].rider_id
            print(f"  New rider added: yes (ID {new_id}, cost "
                  f"{PARAMS['rider_cost']}, funds {SystemManager.funds()})")
        else:
            print("  New rider added: no")

        if rider is None:
            print("  No rider is available (funds or capacity). The order is "
                  "pending and will be retried on each tick.")
            return

        route = PathPlanner.route_points(rider.position, [order.res_pos,
                                                          order.cus_pos])
        eta = math.ceil((len(route) - 1) / max(rider.speed, 1))
        print(f"  Assigned rider: ID {rider.rider_id} at {rider.position}, "
              f"speed {rider.speed} units/tick, state {rider.state_name}")
        print(f"  Route length: {len(route) - 1} units, "
              f"estimated time: {eta} ticks")
        print(DisplayManager.render_map(route=route))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        print(DisplayManager.format_status())

    def cmd_orders(self, args):
        """Show the table of all orders."""
        print(DisplayManager.format_orders())

    def cmd_riders(self, args):
        """Show the status change log of all riders."""
        print(DisplayManager.format_rider_logs())

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = InputManager.parse_int(args[0], "tick count", 1,
                                           MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            self._advance()
        print(self._summary())

    def cmd_run(self, args):
        """Advance the simulation until every order is completed."""
        ticks = 0
        limit = min(PARAMS["max_run_ticks"], MAX_TICKS_PER_COMMAND * 10)
        while OrderManager.active_orders() and ticks < limit:
            self._advance()
            ticks += 1
        pending = len(OrderManager.active_orders())
        print(f"Ran {ticks} ticks. {self._summary()}")
        if pending:
            print(f"{pending} order(s) still open (check funds or capacity).")

    def cmd_map(self, args):
        """Show the ASCII street map with riders and orders."""
        print(DisplayManager.render_map())

    def cmd_save(self, args):
        """Persist the current state to a JSON file."""
        path = save_state(args[0] if args else None)
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """Show previously entered commands."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args):
        """Show the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        SystemManager.stop()


def main():
    """Configure logging and run the interactive simulator."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    DispatchApp().run()


if __name__ == "__main__":
    main()
