"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with::

    python src/main.py

Main loop: each iteration reads one command. The ``tick`` command advances
simulated time by one or more ticks; each tick moves every rider.
"""

import logging
import math

from display_manager import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system, save_state

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000

BANNER = """\
=====================================================
 Food Delivery Order Dispatch System (simulator)
 Type 'help' for commands, 'quit' to exit.
====================================================="""

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  [n] Create an order (prompts if no coordinates given)
  status               [s] Funds, riders and their assigned orders
  orders               [o] Table of all orders
  riders               [r] Event log of every rider status change
  map                  [m] ASCII map with riders and active orders
  tick [n]             [t] Advance simulated time by n ticks (default 1)
  save [file]          [w] Save state to JSON (default dispatch_state.json)
  history              [h] Show command history
  !!                       Repeat the previous command
  help                 [?] Show this help
  quit                 [q] Exit (also 'exit')
Coordinates: integers 0-1000; positions snap to the 100-unit grid."""


class DispatchApp:
    """Ties together input, dispatching and display for the interactive loop."""

    def __init__(self, input_manager=None):
        """Create the application with its collaborating managers.

        Args:
            input_manager: Optional ``InputManager`` (useful for testing).
        """
        self.inputs = input_manager or InputManager()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.handlers = {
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
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the system is stopped."""
        print(BANNER)
        while self.system.is_running():
            try:
                line = self.inputs.read_command()
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            self.execute(line)
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run one command, recovering from any failure."""
        try:
            command, args = self.inputs.parse_line(line)
            self.handlers[command](args)
        except InputError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # error recovery: keep the simulator alive
            logger.exception("Command '%s' failed", line)
            print(f"Unexpected error: {exc}. The system state has been preserved; please retry.")
        self._post_command_check()

    def _post_command_check(self) -> None:
        """Run state-consistency checks and report any problems."""
        for issue in self.system.check_consistency():
            logger.warning("Consistency check: %s", issue)
            print(f"Warning: consistency check failed: {issue}")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args) -> None:
        """Create an order, dispatch it, and show the assigned rider's route."""
        coords = self.inputs.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])

        riders_before = len(self.system.riders())
        order = self.orders.create_order(res_pos, cus_pos)
        self.orders.dispatch_pending()
        added = len(self.system.riders()) > riders_before

        print(f"Order #{order.id} created.")
        print(f"Restaurant grid point: {order.res_pos}")
        print(f"Customer grid point: {order.cus_pos}")
        print(f"New rider added: {'Yes' if added else 'No'}")

        if order.rider_id is None:
            print(f"No rider available; the order stays pending (funds: {self.system.get_funds()}).")
            return

        rider = self.system.find_rider(order.rider_id)
        queued_ahead = len(rider.active_orders()) - 1
        pickup = PathPlanner.route_corners(rider.position, order.res_pos)
        delivery = PathPlanner.route_corners(order.res_pos, order.cus_pos)
        route = pickup + delivery[1:]

        pickup_len = PathPlanner.route_length(pickup)
        delivery_len = PathPlanner.route_length(delivery)
        pickup_ticks = math.ceil(pickup_len / rider.speed)
        delivery_ticks = math.ceil(delivery_len / rider.speed)

        print(f"Assigned to Rider {rider.rider_id} at {rider.position}: "
              f"speed {rider.speed} units/tick, queued orders ahead {queued_ahead}.")
        print(f"Pickup leg: {pickup_len} units, about {pickup_ticks} tick(s).")
        print(f"Delivery leg: {delivery_len} units, about {delivery_ticks} tick(s).")
        print(f"Estimated total (excluding queue): about {pickup_ticks + delivery_ticks} tick(s).")
        print(self.display.render_map(self.system.riders(), self.system.orders(), route))

    def cmd_status(self, args) -> None:
        """Print the funds, rider count and each rider's status and orders."""
        print(self.display.format_status(self.system.get_funds(), self.system.riders()))

    def cmd_orders(self, args) -> None:
        """Print the table of all orders."""
        print(self.display.format_orders(self.system.orders()))

    def cmd_riders(self, args) -> None:
        """Print the recorded status-change log for all riders."""
        print(self.display.format_rider_logs(self.system.riders()))

    def cmd_map(self, args) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders(), self.system.orders()))

    def cmd_tick(self, args) -> None:
        """Advance simulated time by the requested number of ticks."""
        count = self.inputs.parse_positive_count(args, default=1, maximum=MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            self.system.advance_time()
            self.orders.dispatch_pending()
        active = sum(1 for order in self.system.orders() if order.is_active())
        completed = len(self.system.orders()) - active
        print(f"Advanced {count} tick(s). Time: {self.system.sim_time()}. "
              f"Funds: {self.system.get_funds()}. Riders: {len(self.system.riders())}. "
              f"Active orders: {active}. Completed orders: {completed}.")

    def cmd_save(self, args) -> None:
        """Save the simulation state to a JSON file."""
        if len(args) > 1:
            raise InputError("usage: save [file]")
        path = args[0] if args else DEFAULT_SAVE_PATH
        save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()


def main() -> None:
    """Initialise the system and run the interactive dispatcher."""
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_system()
    DispatchApp().run()


if __name__ == "__main__":
    main()
