"""Entry point: command-line food delivery dispatch simulator.

Run with:  python src/main.py [--config config.json]
"""

import argparse
import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from display_manager import DisplayManager  # noqa: E402
from input_manager import CommandError, InputManager  # noqa: E402
from order import DispatchError, OrderManager  # noqa: E402
from order_model import STATUS_REJECTED  # noqa: E402
from system import CONFIG_FILE, SystemManager, init_system  # noqa: E402

LOG_FILE = "dispatch.log"
logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order (restaurant then customer, 0-800).
                            Prompts for coordinates if none are given.
  status               [st] System funds, riders, states and order lists.
  orders               [o]  Details for all orders.
  riders               [r]  Full log of every rider status change.
  tick [n]             [t]  Advance simulated time by n ticks (default 1).
  map                  [m]  Show the current ASCII map.
  history              [h]  Show command history.
  save                 [sv] Save the system state to state.json.
  help                 [?]  Show this help.
  quit / exit          [q]/[x] Save and exit."""


class Application:
    """Interactive command loop tying all modules together."""

    def __init__(self, system: SystemManager) -> None:
        """Create the application.

        Args:
            system: The initialized SystemManager.
        """
        self.system = system
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.orders = OrderManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "map": self.cmd_map,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "save": self.cmd_save,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            try:
                parsed = self.inputs.read_command()
            except CommandError as exc:
                print(f"Error: {exc}")
                continue
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                self.system.shutdown()
                break
            if parsed is None:
                continue
            name, args = parsed
            try:
                self.handlers[name](args)
            except CommandError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected error while running '%s'", name)
                print("An internal error occurred. Running consistency recovery...")
                issues = self.system.check_consistency(repair=True)
                print(f"Recovery finished ({len(issues)} issue(s) repaired).")
        self.system.save_state()

    def cmd_start(self, args):
        """Create an order, dispatch it and show the assigned rider's route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order input cancelled.")
                return
        rx, ry, cx, cy = coords
        order = self.orders.create_order(rx, ry, cx, cy)
        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(f"Restaurant: input ({rx},{ry}) -> grid {order.res_pos}")
        print(f"Customer:   input ({cx},{cy}) -> grid {order.cus_pos}")
        try:
            rider, new_rider = self.orders.dispatch(order)
        except DispatchError as exc:
            order.status = STATUS_REJECTED
            print(f"Order #{order.id} rejected: {exc}")
            return
        if new_rider:
            print(f"New rider recruited: Rider {rider.rider_id if False else self._newest_id()} "
                  f"(funds now {self.system.funds})")
        route = rider.planned_route()
        print(self.display.route_report(rider, route, order.id))
        print(self.display.render_map(self.system.riders, self.orders.active_orders(), route))

    def _newest_id(self) -> int:
        """Return the id of the most recently recruited rider."""
        return int(globalvar.get_value("rider_id_counter", 0))

    def cmd_status(self, args):
        """Print the system snapshot."""
        print(self.display.status_report(self.system.funds, self.system.riders,
                                         self.system.current_tick))

    def cmd_orders(self, args):
        """Print details for all orders."""
        print(self.display.orders_report(self.orders.all_orders()))

    def cmd_riders(self, args):
        """Print the full rider event log."""
        print(self.display.riders_report(self.system.riders))

    def cmd_tick(self, args):
        """Advance simulated time and print the resulting rider events."""
        steps = self.inputs.parse_tick_steps(args)
        start = self.system.current_tick
        self.system.tick(steps)
        events = [e for r in self.system.riders for e in r.log if e["tick"] > start]
        events.sort(key=lambda e: (e["tick"], e["rider_id"]))
        for entry in events:
            print(self.display.format_event(entry))
        if not events:
            print("No rider status changes.")
        print(f"Simulation time is now tick {self.system.current_tick}.")

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_history(self, args):
        """Print the command history."""
        if not self.inputs.history:
            print("No commands entered yet.")
        for index, text in enumerate(self.inputs.history, 1):
            print(f"{index:>4}  {text}")

    def cmd_help(self, args):
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_save(self, args):
        """Persist the system state."""
        if self.system.save_state():
            print("System state saved to state.json.")
        else:
            print("Could not save system state (see dispatch.log).")

    def cmd_quit(self, args):
        """Save the state and end the main loop."""
        self.system.shutdown()
        self.system.save_state()
        print("Goodbye.")


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=CONFIG_FILE,
                        help="JSON configuration file (optional)")
    options = parser.parse_args(argv)
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(options.config)
    Application(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
