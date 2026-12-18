"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import os
import sys
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
import system  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order_model import COMPLETED  # noqa: E402
from path_planner import PathPlanner  # noqa: E402

logger = logging.getLogger("dispatch")

BANNER = "Food Delivery Order Dispatch System (8x8 grid, 800x800 units)"
HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer grid coordinates 0-800).
                       Shows assignment, estimated time and route map.
  status               System funds, riders, their state and assigned orders.
  orders               Details of all orders (start, locations, distance, time, rider).
  riders               Event log of every rider status change.
  map                  ASCII map with riders, active orders and recent rider trails.
  tick [n]             Advance simulated time by n ticks (default 1).
  run                  Advance time until all assigned orders are delivered.
  history              Show command history.
  save [path]          Save state to a JSON file (default dispatch_state.json).
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, tk, ru, hi, h, q, x. Type !! to repeat the last command."""


class Dispatcher:
    """Routes parsed commands to the simulation components."""

    def __init__(self, manager: system.SystemManager, display: DisplayManager, inputs: InputManager) -> None:
        """Bind the system, display and input components.

        Args:
            manager: System manager instance.
            display: Display manager instance.
            inputs: Input manager instance.
        """
        self.manager = manager
        self.orders = manager.order_manager
        self.display = display
        self.inputs = inputs
        self.reported = set()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def handle(self, command: str, args: List[str]) -> None:
        """Dispatch ``command`` to its handler."""
        handler = self.handlers.get(command)
        if handler is None:
            raise ValueError(f"Unknown command '{command}'.")
        handler(args)

    def _order_markers(self, orders) -> list:
        """Return map markers for the restaurant and customer of each order."""
        markers = []
        for order in orders:
            markers.append((order.res_pos[0], order.res_pos[1], "S"))
            markers.append((order.cus_pos[0], order.cus_pos[1], "C"))
        return markers

    def _report_completions(self) -> None:
        """Print a line for each order delivered since the last report."""
        for order in self.manager.orders:
            if order.status == COMPLETED and order.id not in self.reported:
                self.reported.add(order.id)
                print(
                    f"Order #{order.id} delivered by rider #{order.rider_id} at tick "
                    f"{order.complete_tick} (distance {order.distance}, "
                    f"time {order.time_taken} ticks, efficiency {order.efficiency})."
                )

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and show the planned route."""
        tokens = args if args else self.inputs.prompt_coordinates()
        values = InputManager.parse_coordinates(tokens)
        order = self.orders.create_order(values[:2], values[2:])
        print(
            f"Order #{order.id} created. Restaurant grid point {order.res_pos}, "
            f"customer grid point {order.cus_pos}."
        )
        rider, recruited = self.manager.dispatch_order(order)
        if rider is None:
            print(
                f"Order #{order.id} is pending: no rider is available and funds "
                f"({self.manager.funds}) are too low to recruit one."
            )
            return
        eta = self.orders.estimate_ticks(rider, order)
        route = [rider.position] + PathPlanner.plan_order_route(
            rider.position, order.res_pos, order.cus_pos
        )
        print(self.display.format_assignment(order, rider, eta, recruited, self.manager.funds))
        print(
            self.display.render_map(
                riders=[rider],
                markers=self._order_markers([order]),
                routes=[route],
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        issues = self.manager.check_consistency()
        print(
            self.display.format_status(
                self.manager.funds,
                self.manager.riders,
                self.orders.pending_count(),
                issues,
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.format_orders(self.manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the event log of all riders."""
        print(self.display.format_rider_log(self.manager.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders, active orders and trails."""
        active = [o for o in self.manager.orders if o.status != COMPLETED]
        routes = [r.trail[-20:] for r in self.manager.riders if len(r.trail) > 1]
        print(
            self.display.render_map(
                riders=self.manager.riders,
                markers=self._order_markers(active),
                routes=routes,
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("Tick count must be an integer.") from None
        if not 1 <= count <= 10000:
            raise ValueError("Tick count must be between 1 and 10000.")
        for _ in range(count):
            self.manager.advance_tick()
        self._report_completions()
        print(f"Simulated time is now tick {self.manager.tick}.")

    def cmd_run(self, args: List[str]) -> None:
        """Advance time until all assigned orders are delivered."""
        ticks = self.manager.run_until_idle()
        self._report_completions()
        print(f"Ran {ticks} tick(s); simulated time is now tick {self.manager.tick}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        self.manager.save_state(path)
        print(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)
        print("Goodbye.")


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description=BANNER)
    parser.add_argument("--config", help="Path to a JSON configuration file.")
    parser.add_argument("--save", help="Save the final state to this JSON file on exit.")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging to stderr.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config = system.load_config(args.config)
    manager = system.init_system(config)
    inputs = InputManager()
    dispatcher = Dispatcher(manager, DisplayManager(), inputs)

    print(BANNER)
    print(f"Starting funds: {manager.funds}. Type 'help' for commands.")

    while globalvar.get_value("running", True):
        try:
            line = inputs.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line.strip():
            continue
        try:
            command, command_args = inputs.parse(line)
            dispatcher.handle(command, command_args)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:  # pragma: no cover - defensive recovery
            logger.exception("Unexpected error while handling %r", line)
            print(f"Unexpected error: {exc}. Attempting state recovery.")
            issues = manager.check_consistency(recover=True)
            for issue in issues:
                print(f"  - {issue}")

    if args.save:
        try:
            manager.save_state(args.save)
            print(f"State saved to {args.save}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
