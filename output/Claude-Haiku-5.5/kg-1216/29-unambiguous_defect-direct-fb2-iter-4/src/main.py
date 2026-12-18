"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop is one tick of simulated time: pressing Enter
(or ``step N``) advances the clock, and every rider moves on each tick.
Other commands inspect or modify the system without advancing time.
"""

import argparse
import logging
import math
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import config  # noqa: E402
import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager  # noqa: E402

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]   place an order: restaurant then customer (0-800); prompts if omitted
  status   (s)          system funds, riders, status and assigned orders
  orders   (o)          all orders with timing, distance and rider
  riders   (r)          per-rider status-change log
  map      (m)          ASCII map of riders, orders and streets
  step [n]              advance time by n ticks (default 1); Enter does the same
  history  (hist)       recent command history (Up/Down also work where readline exists)
  save [path]           write a JSON snapshot of the system state
  help     (h, ?)       show this help
  quit     (q)  exit (x) leave the simulator"""


class Simulator:
    """Wire the managers together and run the command loop."""

    def __init__(
        self,
        settings=None,
        state_path: str = DEFAULT_STATE_FILE,
        input_manager: InputManager = None,
    ) -> None:
        """Create all managers.

        Args:
            settings: Optional configuration overrides.
            state_path: Default file used by ``save``.
            input_manager: Optional injected input handler.
        """
        self.system = SystemManager(settings)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.inputs = input_manager or InputManager()
        self.state_path = state_path

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units).")
        print("Type 'help' for commands. Press Enter to advance one tick.")
        while self.system.is_running():
            try:
                line = self.inputs.read_line(f"[tick {self.system.tick}] > ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.dispatch(line)
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected error while handling %r", line)
                print("An internal error occurred. Checking and recovering system state...")
                self._recover()

    def dispatch(self, line: str) -> None:
        """Route one parsed command to its handler.

        Args:
            line: Raw user input.
        """
        name, args = self.inputs.parse_command(line)
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }
        handler = handlers.get(name)
        if handler is None:
            print(f"Unknown command '{name}'. Type 'help' for the command list.")
            return
        handler(args)

    def _recover(self) -> None:
        """Run consistency checks and report any repairs made."""
        issues = self.system.check_consistency()
        if issues:
            print(f"Recovered {len(issues)} issue(s); see log for details.")

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args) -> None:
        """Place an order and show the assignment with its route map.

        Args:
            args: Optional four coordinate tokens; prompts if empty.
        """
        if args:
            try:
                coords = self.inputs.parse_coordinates(args)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
                return
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return
        try:
            order = self.orders.create_order(coords)
            rider, new_rider = self.orders.assign_order(order)
        except (ValueError, RuntimeError) as exc:
            print(f"Could not place order: {exc}")
            return

        waypoints = self.planner.build_trip(rider.position, [order.res_pos, order.cus_pos])
        trip_len = self.planner.route_length(rider.position, waypoints)
        eta = math.ceil(trip_len / rider.speed) if rider.speed else 0
        route_points = self.planner.expand_path(rider.position, waypoints)

        print(f"Order #{order.id} accepted.")
        print(f"  Input     : {coords[0]},{coords[1]} -> {coords[2]},{coords[3]}")
        print(f"  Restaurant: grid {order.res_pos}")
        print(f"  Customer  : grid {order.cus_pos}")
        print(f"  New rider added: {'Yes' if new_rider else 'No'}")
        print(f"  Assigned rider : #{rider.rider_id} (speed {rider.speed} units/tick)")
        print(f"  Distance {trip_len} units, estimated {eta} tick(s) from current position")
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders(),
            route_points=route_points,
        ))

    def cmd_status(self, _args) -> None:
        """Show funds and rider details."""
        print(self.display.render_status(
            self.system.funds,
            self.system.tick,
            self.system.riders,
            self.system.max_riders,
        ))

    def cmd_orders(self, _args) -> None:
        """Show all orders, completed and active."""
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, _args) -> None:
        """Show each rider's recorded status changes."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, _args) -> None:
        """Show the ASCII map."""
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders(),
        ))

    def cmd_step(self, args) -> None:
        """Advance simulated time.

        Args:
            args: Optional tick count.
        """
        try:
            count = self.inputs.parse_step_count(args)
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return
        for _ in range(count):
            self.system.advance_tick()
        issues = self.system.check_consistency()
        if issues:
            print(f"Recovered {len(issues)} issue(s) during time advance.")
        print(f"Advanced {count} tick(s); now at tick {self.system.tick}.")

    def cmd_history(self, _args) -> None:
        """Print recent command history."""
        entries = self.inputs.history()
        if not entries:
            print("No command history yet.")
            return
        for index, entry in enumerate(entries, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_save(self, args) -> None:
        """Write a JSON snapshot of the system.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else self.state_path
        try:
            config.save_snapshot(path, self.system.snapshot())
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_help(self, _args) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, _args) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def main(argv=None) -> int:
    """Parse arguments and start the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--state", default=DEFAULT_STATE_FILE,
                        help="default path used by the save command")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = config.load_settings(args.config)
    simulator = Simulator(settings=settings, state_path=args.state)
    simulator.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
