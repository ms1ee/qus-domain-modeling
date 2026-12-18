"""Entry point: command-line food delivery dispatch simulator."""

import argparse
import logging
import sys
from typing import Callable, List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from rider import RIDER_IDLE, STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Create an order: restaurant then customer coords
  status               (st)  Funds, riders and their active orders
  orders               (o)   All orders with timing and efficiency
  riders               (r)   Status-change history of every rider
  map                  (m)   ASCII map of riders, restaurants and customers
  tick [n]             (t)   Advance the simulation by n ticks (default 1)
  history                    List recent commands (use !N or !! to repeat)
  help                 (h)   Show this help
  quit / exit          (q/e) Exit the program"""


class App:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path: Optional[str] = None,
                 snapshot_path: Optional[str] = None,
                 reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Initialise the system and the interaction components.

        Args:
            config_path: Optional JSON configuration file.
            snapshot_path: Optional file to write a snapshot to on exit.
            reader: Line reader (injectable for testing).
            writer: Output function (injectable for testing).
        """
        self.system: SystemManager = init_system(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(reader, writer)
        self.snapshot_path = snapshot_path
        self._out = writer

    def _print(self, text: str = "") -> None:
        """Write a line of output."""
        self._out(text)

    def run(self) -> None:
        """Run the command loop until the user quits or input ends."""
        self._print("Food Delivery Dispatch Simulator")
        self._print(HELP_TEXT)
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                self._print()
                break
            if not line:
                continue
            try:
                name, args = self.inputs.resolve_command(line)
            except ValueError as exc:
                self._print(f"Error: {exc}")
                continue
            try:
                getattr(self, f"cmd_{name}")(args)
            except ValueError as exc:
                self._print(f"Input error: {exc}")
            except Exception:  # keep the simulator alive on unexpected errors
                logger.exception("Unexpected error while running '%s'", name)
                self._print("An unexpected error occurred; state preserved.")
            self.system.check_consistency()
        self.shutdown()

    def shutdown(self) -> None:
        """Save the snapshot if configured and stop the loop."""
        self.system.shutdown()
        if self.snapshot_path:
            try:
                self.system.save_snapshot(self.snapshot_path)
                self._print(f"Snapshot saved to {self.snapshot_path}")
            except OSError as exc:
                logger.error("Snapshot failed: %s", exc)
                self._print(f"Could not save snapshot: {exc}")
        self._print("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order."""
        if args:
            coords = InputManager.parse_coordinates(" ".join(args))
        else:
            coords = self.inputs.prompt_coordinates()
        if coords is None:
            self._print("Order entry cancelled.")
            return
        order = self.orders.create_order((coords[0], coords[1]),
                                         (coords[2], coords[3]))
        rider, recruited = self.system.dispatch_order(order)
        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"  Restaurant grid position: {order.res_pos}")
        self._print(f"  Customer grid position:   {order.cus_pos}")
        if rider is None:
            self._print(f"  Order is pending: no rider available and funds "
                        f"({self.system.funds}) are below the recruitment "
                        f"threshold.")
            return
        if recruited:
            self._print(f"  New rider recruited: R{rider.rider_id} "
                        f"(cost {self.system.config['recruit_cost']}, "
                        f"funds now {self.system.funds}).")
        else:
            self._print("  No new rider added.")
        self._print(f"  Assigned to R{rider.rider_id} at {rider.position}, "
                    f"state {rider.state_name}, speed {rider.speed} units/tick.")
        ticks = rider.estimate_ticks(order)
        route = rider.route_nodes(order)
        length = sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                     for a, b in zip(route, route[1:]))
        self._print(f"  Estimated route length {length} units, about {ticks} "
                    f"ticks (this order alone).")
        self._print("Route map:")
        self._print(self.display.render_map(riders=[rider], orders=[order],
                                            route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, riders and their active orders."""
        self._print(self.display.status_report(self.system.funds,
                                               self.system.time,
                                               self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self._print(self.display.orders_report(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider's status-change history."""
        self._print(self.display.riders_report(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Render the current map."""
        self._print(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation and report events that occurred."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("tick count must be an integer") from None
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            before = {r.rider_id: len(r.log) for r in self.system.riders}
            self.system.tick()
            for rider in self.system.riders:
                for entry in rider.log[before.get(rider.rider_id, 0):]:
                    if entry["event"] == "spawn":
                        continue
                    order = ("" if entry["order_id"] is None
                             else f" order #{entry['order_id']}")
                    self._print(f"  t={entry['time']} R{rider.rider_id} "
                                f"{entry['event']}{order} at "
                                f"({entry['x']},{entry['y']})")
        self._print(f"Simulated time is now {self.system.time}.")

    def cmd_history(self, args: List[str]) -> None:
        """List recent commands with their numbers."""
        if not self.inputs.history:
            self._print("History is empty.")
            return
        for number, text in enumerate(self.inputs.history, start=1):
            self._print(f"  {number:>3}: {text}")

    def cmd_help(self, args: List[str]) -> None:
        """Show command help."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Exit the program."""
        self.shutdown_requested()

    def cmd_exit(self, args: List[str]) -> None:
        """Exit the program (alias of quit)."""
        self.shutdown_requested()

    def shutdown_requested(self) -> None:
        """Mark the loop for termination; ``run`` performs the shutdown."""
        self.system.shutdown()


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, configure logging and run the simulator.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit status.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch "
                                                 "simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--snapshot", help="file to save state to on exit")
    parser.add_argument("--log", default="simulator.log",
                        help="log file path (default: simulator.log)")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        filename=args.log,
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = App(config_path=args.config, snapshot_path=args.snapshot)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
