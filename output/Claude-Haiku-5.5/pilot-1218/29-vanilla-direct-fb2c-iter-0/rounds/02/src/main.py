"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` from the project root. Options:
    --load FILE   restore a previously saved state
    --debug       enable debug logging
    --log-file F  write logs to a file instead of stderr
"""

import argparse
import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider
from system import SystemManager, init_system, load_state

logger = logging.getLogger("dispatch")

MAX_TICK_COMMAND = 10000


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, load_path: str = None) -> None:
        """Initialize the system, optionally from a saved state file.

        Args:
            load_path: Optional JSON state file to restore.

        Raises:
            OSError: If the state file cannot be read.
            ValueError: If the state file is invalid.
        """
        if load_path:
            self.system = load_state(load_path)
        else:
            init_system()
            self.system = SystemManager()
        self.orders: OrderManager = self.system.orders
        self.display = DisplayManager()
        self.inputs = InputManager()
        self._handlers = {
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

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            raw = self.inputs.read_line("dispatch> ")
            if raw is None:
                print("\nEnd of input, exiting.")
                break
            try:
                line = self.inputs.expand(raw)
                if not line:
                    continue
                self.inputs.add_history(line)
                command, args = self.inputs.parse(line)
                self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except ValueError as exc:
                print(f"Invalid value: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("unexpected failure")
                print(f"Unexpected error: {exc}. Attempting recovery...")
                self.system.repair()
        print("Goodbye.")

    def _riders(self):
        return globalvar.get_value("riders", [])

    def _find_rider(self, rider_id: int) -> Rider:
        rider = self.system.find_rider(rider_id)
        if rider is None:
            raise InputError(f"rider {rider_id} not found")
        return rider

    def cmd_start(self, args) -> None:
        """Create an order, assign a rider and show the route map.

        Args:
            args: Four coordinate tokens, or empty to be prompted.
        """
        if not args:
            line = self.inputs.read_line(
                "Restaurant x y and customer x y: ")
            if line is None:
                return
            args = line.replace(",", " ").split()
        rx, ry, cx, cy = self.inputs.parse_order_coordinates(args)

        riders_before = len(self._riders())
        order = self.orders.create_order((rx, ry), (cx, cy))
        self.system.process_pending()
        added = len(self._riders()) - riders_before

        print(f"Restaurant: input ({rx}, {ry}) -> grid point {order.res_pos}")
        print(f"Customer:   input ({cx}, {cy}) -> grid point {order.cus_pos}")
        if added:
            newest = self._riders()[-1].rider_id
            print(f"New rider added: yes (rider {newest}, {added} recruited)")
        else:
            print("New rider added: no")
        print(f"Order ID: {order.id} | distance {order.distance}")

        if order.rider_id is None:
            print("No rider could take this order yet; it stays pending.")
            return

        rider = self._find_rider(order.rider_id)
        points, ticks = PathPlanner.route(
            (rider.x, rider.y), [order.res_pos, order.cus_pos], rider.speed)
        print(f"Assigned to rider {rider.rider_id} | speed {rider.speed} "
              f"units/tick | estimated time {ticks} ticks")
        if len(rider.orders) > 1:
            print("(Estimate covers this order only; queued orders are "
                  "not included.)")
        print("Route map (* = planned path):")
        print(self.display.render_map(
            self._riders(), self.orders.active_orders(), route=points))

    def cmd_status(self, args) -> None:
        """Show funds, riders and consistency state."""
        issues = self.system.check_consistency()
        print(self.display.format_status(self.system.funds, self._riders(),
                                         issues))

    def cmd_orders(self, args) -> None:
        """Show every order."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args) -> None:
        """Show every rider status change log entry."""
        print(self.display.format_rider_logs(self._riders()))

    def cmd_map(self, args) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self._riders(),
                                      self.orders.active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by the requested number of ticks."""
        count = InputManager.parse_positive_int(args, 1, MAX_TICK_COMMAND)
        self.system.run_ticks(count)
        print(f"Advanced {count} tick(s). Current time: {self.system.clock}")

    def cmd_save(self, args) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
            print(f"State saved to {path}")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv=None) -> int:
    """Parse arguments, configure logging and run the application.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--load", metavar="FILE",
                        help="restore state from a JSON file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    parser.add_argument("--log-file", metavar="FILE",
                        help="write log output to FILE")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )

    try:
        app = DispatchApp(load_path=args.load)
    except (OSError, ValueError) as exc:
        print(f"Failed to start: {exc}")
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
