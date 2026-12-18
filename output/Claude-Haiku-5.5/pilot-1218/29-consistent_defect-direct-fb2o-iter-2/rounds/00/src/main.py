"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Each ``tick`` command advances the
simulation by one (or ``n``) time units. Use ``help`` to list commands.
"""

import argparse
import logging
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import RIDER_SPEED
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """\
Commands (shortcut in parentheses):
  start [rx ry cx cy]  (n)  Create an order. Restaurant then customer
                            coordinates, integers 0-1000.
  status               (s)  Funds, riders, and their current status.
  orders               (o)  Details of all orders.
  riders               (r)  Status change history of every rider.
  map                  (m)  ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  history                   Show command history. !! repeats the last command,
                            !N repeats history entry N.
  help                 (h)  Show this help.
  quit                 (q)  Exit (also: exit).
Map legend: R=rider S=restaurant C=customer #=street .=empty *=route
"""


class SimulatorApp:
    """Interactive command loop coordinating all simulator modules."""

    def __init__(self, config_path: Optional[str] = None,
                 state_path: Optional[str] = None) -> None:
        """Initialize system state and the command handlers.

        Args:
            config_path: Optional JSON configuration file.
            state_path: Optional file to save a snapshot to on exit.
        """
        init_system()
        self.system = SystemManager()
        if config_path:
            self.system.load_config(config_path)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.state_path = state_path
        self._handlers = {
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> int:
        """Run the interactive loop until quit or end of input.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_command("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            self.process_line(line)
        self._shutdown()
        return 0

    def process_line(self, line: str) -> None:
        """Execute one command line with error handling and recovery.

        Args:
            line: Raw command line typed by the user.
        """
        try:
            expanded = self.inputs.expand(line)
            if not expanded:
                return
            self.inputs.record(expanded)
            command, args = self.inputs.parse(expanded)
            handler = self._handlers.get(command)
            if handler is None:
                print(f"Unknown command '{command}'. Type 'help' for a list.")
                return
            handler(args)
        except InputError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:
            logger.exception("Unexpected error handling %r", line)
            print(f"Unexpected error: {exc}. Attempting to recover state.")
        finally:
            for issue in self.system.check_consistency():
                print(f"Recovered: {issue}")

    def _shutdown(self) -> None:
        """Save the optional state snapshot before exiting."""
        if self.state_path:
            if self.system.save_state(self.state_path):
                print(f"State saved to {self.state_path}")
            else:
                print("Could not save state; see log for details.")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order from four coordinates and dispatch it.

        Args:
            args: Optional coordinates; prompted for if omitted.
        """
        if args:
            values = InputManager.parse_coordinates(args)
        else:
            print("Enter: restaurant_x restaurant_y customer_x customer_y "
                  "(0-1000 each)")
            values = InputManager.parse_coordinates(
                self.inputs.read_command("start> ").split())
        rx, ry, cx, cy = values
        order, recruited, rider = self.orders.submit_order((rx, ry), (cx, cy))

        lines = [
            f"Order #{order.id} created at tick {order.created_time}.",
            f"Restaurant grid point: {order.res_pos} (input {rx}, {ry})",
            f"Customer grid point:   {order.cus_pos} (input {cx}, {cy})",
        ]
        if recruited:
            lines.append(f"New rider recruited: {recruited} "
                         f"(system funds now {self.system.funds})")
        else:
            lines.append("No new rider recruited.")
        if rider is None:
            lines.append("No rider is available; the order is pending.")
        else:
            route = self.planner.plan_route(rider.position,
                                            [order.res_pos, order.cus_pos])
            length = PathPlanner.route_length(route)
            ticks = PathPlanner.estimate_ticks(length, RIDER_SPEED)
            to_restaurant = PathPlanner.manhattan(rider.position, order.res_pos)
            lines.append(f"Assigned rider: #{rider.rider_id} "
                         f"(distance to restaurant: {to_restaurant})")
            lines.append(f"Speed: {RIDER_SPEED} units/tick, route length: "
                         f"{length} units, estimated time: {ticks} ticks")
            lines.append("Route map:")
            lines.append(self.display.render_map(riders=[rider],
                                                 orders=[order],
                                                 route=route))
        print("\n".join(lines))

    def cmd_status(self, args: List[str]) -> None:
        """Print funds, rider count, and each rider's status."""
        print(self.display.render_status(self.system.funds,
                                         self.system.current_time(),
                                         self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Print the details of all orders."""
        print(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change history of every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (1-1000, default 1).
        """
        count = InputManager.parse_optional_int(args, 1, 1, 1000)
        for _ in range(count):
            self._advance_one_tick()

    def _advance_one_tick(self) -> None:
        """Assign pending orders, advance one tick, and print new events."""
        start_index = {r.rider_id: len(r.log) for r in self.system.riders}
        self.orders.process_pending()
        now = self.system.tick()
        events = []
        for rider in self.system.riders:
            begin = start_index.get(rider.rider_id, 0)
            for entry in rider.log[begin:]:
                if entry["event"] == "spawn":
                    continue
                order = "-" if entry["order_id"] is None else f"#{entry['order_id']}"
                events.append(f"  [t={entry['time']}] Rider #{rider.rider_id} "
                              f"{entry['event']} (order {order})")
        print(f"Tick {now} (funds: {self.system.funds})")
        for event in events:
            print(event)

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history with entry numbers."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: Optional[List[str]] = None) -> int:
    """Parse command-line arguments and run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", default=None,
                        help="JSON file with system parameters")
    parser.add_argument("--save-state", default=None,
                        help="JSON file to save the final state to")
    parser.add_argument("--log-level", default="WARNING",
                        help="Logging level (DEBUG, INFO, WARNING, ERROR)")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = SimulatorApp(config_path=args.config, state_path=args.save_state)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
