"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config path.json]``.
"""

import logging
import os
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import COMMANDS, InputManager
from order import OrderManager
from order_model import COMPLETED
from path_planner import PathPlanner
from rider import DELIVERING
from system import init_system

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_RUN_TICKS = 1000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order; prompts if no coordinates given
  status               (st) System funds and every rider's state
  orders               (o)  Details of all orders
  riders               (r)  Full rider status-change log
  map                  (m)  ASCII map of riders and active orders
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  save [path]          (w)  Save system state to JSON
  check                (c)  Run system consistency checks
  history              (hi) Show command history
  help                 (h)  Show this help
  quit | exit          (q/x) Leave the program
Coordinates are integers 0-800; each is snapped to its 100-unit cell centre."""


class DispatchApp:
    """Wires the managers together and runs the interactive command loop."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and all helper managers.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system = init_system(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "check": self._cmd_check,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self, reader: Callable[[str], str] = input) -> None:
        """Run the main loop until the user quits or input ends.

        Args:
            reader: Function used to read a command line.
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = reader("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            command, args = self.inputs.parse(line)
            if not command:
                continue
            handler = self._handlers.get(command)
            if handler is None:
                print(f"Unknown command '{command}'. "
                      f"Valid: {', '.join(COMMANDS)}")
                continue
            try:
                handler(args)
            except Exception:  # noqa: BLE001 - keep the loop alive
                logger.exception("Command '%s' failed", command)
                print("An unexpected error occurred; state was checked "
                      "and recovered.")
                self.system.repair()

    # ----- command handlers ----------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order, then show the planned route."""
        try:
            if args:
                coords = self.inputs.parse_coordinates(args)
            else:
                print("Enter restaurant and customer coordinates (0-800):")
                coords = self.inputs.prompt_coordinates()
        except ValueError as exc:
            print(f"Invalid input: {exc}")
            return

        order = self.orders.create_order(coords[:2], coords[2:])
        recruited = self.system.maybe_recruit(
            len(self.orders.pending_orders()))
        rider = self.orders.dispatch(order)
        if rider is None:
            print("No rider could accept the order; it remains pending. "
                  f"Funds: {self.system.funds}")
            return

        print(f"Order #{order.id} accepted at tick {self.system.tick}.")
        print(f"  Restaurant grid cell centre: {order.res_pos}")
        print(f"  Customer grid cell centre:   {order.cus_pos}")
        print(f"  New rider added: {'yes (#%d)' % rider.rider_id if recruited else 'no'}")
        print(f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
              f"speed {rider.speed} units/tick")

        stops = self._rider_stops(rider)
        path, ticks = self.planner.simulate_route(
            rider.x, rider.y, stops, rider.speed)
        print(f"  Estimated time to finish queued route: {ticks} tick(s) "
              f"over {len(path) - 1} unit-steps of travel")
        print(self.display.render_map(
            self.system.riders, self.orders.active_orders(), path))

    @staticmethod
    def _rider_stops(rider) -> List:
        """Return the ordered destinations a rider still has to visit."""
        stops = []
        for index, order in enumerate(rider.orders):
            if index == 0 and rider.state == DELIVERING:
                stops.append(order.cus_pos)
                continue
            stops.append(order.res_pos)
            stops.append(order.cus_pos)
        return stops

    def _cmd_status(self, _args: List[str]) -> None:
        """Print funds and each rider's state and orders."""
        print(self.display.format_status(
            self.system.funds, self.system.riders, self.system.tick))
        active = self.orders.active_orders()
        print(f"Active orders: {len(active)}")

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print details for every order."""
        print(self.display.format_orders(self.orders.orders))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print the status-change log of every rider."""
        print(self.display.format_rider_log(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(
            self.system.riders, self.orders.active_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation and report completed deliveries."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print("Usage: tick [n] where n is a positive integer")
                return
            if not 1 <= count <= MAX_RUN_TICKS:
                print(f"n must be between 1 and {MAX_RUN_TICKS}")
                return
        before = {o.id for o in self.orders.completed_orders()}
        self.system.run_ticks(count)
        after = self.orders.completed_orders()
        finished = [o.id for o in after if o.id not in before]
        print(f"Simulated {count} tick(s). Current tick: {self.system.tick}.")
        if finished:
            print(f"Delivered orders: {', '.join(str(i) for i in finished)}")
        self._report_issues()

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save(path)
            print(f"System state saved to {path}.")
        except OSError as exc:
            print(f"Could not save to '{path}': {exc}")

    def _cmd_check(self, _args: List[str]) -> None:
        """Run consistency checks and report the result."""
        issues = self.system.check_consistency()
        if issues:
            self._report_issues()
        else:
            print("System state is consistent.")

    def _cmd_history(self, _args: List[str]) -> None:
        """Print previously entered commands."""
        if not self.inputs.history:
            print("No command history yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def _cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running = False
        print("Goodbye.")

    def _report_issues(self) -> None:
        """Print consistency issues and repair them if any exist."""
        issues = self.system.check_consistency()
        if issues:
            print("Consistency issues found and repaired:")
            for issue in issues:
                print(f"  - {issue}")
            self.system.repair()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit status.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = None
    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args):
            print("Usage: main.py [--config PATH]")
            return 2
        config_path = args[index + 1]
    elif os.path.exists("dispatch_config.json"):
        config_path = "dispatch_config.json"

    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        app = DispatchApp(config_path)
    except (OSError, ValueError) as exc:
        print(f"Failed to load configuration: {exc}")
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
