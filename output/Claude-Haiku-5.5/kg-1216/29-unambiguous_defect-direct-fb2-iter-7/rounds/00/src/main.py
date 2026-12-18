"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import math
import sys
from typing import Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800).
                           Prompts for values if none are given.
  status [st]              Show funds, tick, and every rider with its orders.
  orders [o]               Show all orders with time, distance and rider.
  riders [r]               Show the full status-change log of every rider.
  map [m]                  Show the ASCII map with riders and active orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  save [path] [v]          Export state to JSON (default state.json).
  history [hi]             Show command history. Use !n to re-run entry n.
  help [h, ?]              Show this help.
  quit [q] / exit [x]      Leave the program."""


class DispatchApp:
    """Interactive application that wires managers to command handlers."""

    def __init__(self, system: SystemManager, save_path: str = "state.json") -> None:
        """Create the application.

        Args:
            system: The initialized SystemManager.
            save_path: Default destination for the save command.
        """
        self.system = system
        self.orders = OrderManager(system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.save_path = save_path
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
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until quit/exit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Command failed: %s", line)
                print("Unexpected error while running the command; system state preserved.")
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and dispatch a single command line."""
        try:
            expanded = self.inputs.expand_history(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        command, args = self.inputs.parse(expanded)
        if command is None:
            print(f"Unknown command: '{expanded.split()[0]}'. Type 'help' for commands.")
            return
        self.handlers[command](args)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it, and show the route map for the rider."""
        try:
            if args:
                coords = self.inputs.parse_coordinates(args)
            else:
                coords = self.inputs.prompt_coordinates()
        except ValueError as exc:
            print(f"Error: {exc}")
            return

        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        order, added = self.orders.submit(restaurant, customer)
        tick = globalvar.get_value("tick", 0)
        print(f"Order #{order.id} created at tick {tick}.")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")
        print(f"  Restaurant-to-customer distance: {order.distance} units")
        if added:
            new_rider = self.system.riders[-1]
            print(f"  New rider added: #{new_rider.rider_id} (cost {self.system.config['recruit_cost']})")
        else:
            print("  No new rider added.")

        if order.rider_id is None:
            print("  No rider has capacity right now; the order is queued as unassigned.")
            return

        rider = self.orders.find_rider(order.rider_id)
        if rider is None:
            print("  Internal error: assigned rider not found.")
            return
        queued = len(rider.orders) - 1
        first_leg = self.planner.plan(rider.position, order.res_pos, [])
        second_leg = self.planner.plan(order.res_pos, order.cus_pos, [])
        route = first_leg + second_leg[1:]
        print(f"  Assigned to rider #{rider.rider_id}.")
        print("  " + self.display.render_route_summary(rider, route, queued)[0:])
        print()
        print(self.display.render_map(self.system.riders, [order], route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        print(
            self.display.render_status(
                self.system.funds,
                int(globalvar.get_value("tick", 0)),
                self.system.riders,
            )
        )
        issues = self.system.check_consistency()
        if issues:
            print("Consistency warnings:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.render_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log for every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map(self.system.riders, globalvar.get_value("orders", [])))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation and print the events that occurred."""
        count = 1
        if args:
            try:
                count = self.inputs.parse_int(args[0], "tick count", 1, 1000)
            except ValueError as exc:
                print(f"Error: {exc}")
                return
        for _ in range(count):
            before: Dict[int, int] = {r.rider_id: len(r.log) for r in self.system.riders}
            self.system.tick()
            self.orders.dispatch_pending()
            for rider in self.system.riders:
                for entry in rider.log[before.get(rider.rider_id, 0):]:
                    order = "" if entry["order_id"] is None else f" order #{entry['order_id']}"
                    print(
                        f"  t={entry['time']} rider #{rider.rider_id}: "
                        f"{entry['event']}{order} at ({entry['x']},{entry['y']})"
                    )
        print(f"Now at tick {globalvar.get_value('tick', 0)}. Funds: {self.system.funds}")

    def cmd_save(self, args: List[str]) -> None:
        """Export the current state to a JSON file."""
        path = args[0] if args else self.save_path
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Print previously entered commands with their numbers."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="config.json", help="JSON configuration file")
    parser.add_argument("--save-path", default="state.json", help="default export path")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity",
    )
    parser.add_argument("--log-file", default=None, help="write logs to this file")
    return parser.parse_args(argv)


def setup_logging(level: str, log_file: Optional[str]) -> None:
    """Configure application logging."""
    handlers: List[logging.Handler]
    if log_file:
        handlers = [logging.FileHandler(log_file, encoding="utf-8")]
    else:
        handlers = [logging.StreamHandler(sys.stderr)]
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.log_level, args.log_file)
    system = init_system(args.config)
    app = DispatchApp(system, save_path=args.save_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
