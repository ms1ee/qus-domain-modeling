"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

from __future__ import annotations

import logging
import sys

import globalvar
from config import CONFIG, LOGGER, load_config
from display import DisplayManager
from input_manager import InputManager
from order import find_best_rider_for_order, get_order_manager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import init_system

DEFAULT_SAVE_PATH = "dispatch_state.json"

HELP_TEXT = """Commands (shortcuts in parentheses):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-800).
  status               (st) Show system funds and every rider's state and orders.
  orders               (o)  Show all orders with distance, time taken and rider.
  riders               (r)  Show every rider's status-change log.
  map                  (m)  Show the ASCII map with riders and active orders.
  step [n]             (t)  Advance the simulation by n ticks (default 1).
  save [path]          (w)  Save state and order history to a JSON file.
  history              (hist) Show command history; '!!' repeats last, '!n' repeats entry n.
  help                 (h, ?) Show this help.
  quit / exit          (q, x) Leave the program."""


class DispatchApp:
    """Interactive application wiring managers and command handlers."""

    def __init__(self, config_path: str | None = None) -> None:
        """Initialize configuration, system state and helper managers.

        Args:
            config_path: Optional JSON configuration file path.
        """
        if config_path:
            try:
                load_config(config_path)
            except (OSError, ValueError) as exc:
                print(f"Warning: could not load configuration ({exc}); using defaults.")
        self.system = init_system()
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.input = InputManager()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running_state"):
            try:
                command, args = self.input.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not command:
                continue
            try:
                self.dispatch(command, args)
            except Exception as exc:  # keep the simulation alive on errors
                LOGGER.exception("Command '%s' failed", command)
                print(f"Error: {exc}. System state preserved; please try again.")
            self.system.check_consistency()
        print("Goodbye.")

    def dispatch(self, command: str, args: list[str]) -> None:
        """Route a parsed command to its handler.

        Args:
            command: Command name.
            args: Argument tokens.
        """
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the list of commands.")
            return
        handler(args)

    def cmd_start(self, args: list[str]) -> None:
        """Create an order, assign a rider and show the planned route.

        Args:
            args: Optional four coordinates; prompted for if omitted.
        """
        if len(args) == 4:
            try:
                coords = InputManager.parse_coordinates(args)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
                return
        else:
            coords_or_none = self.input.read_coordinates(
                "Enter restaurant_x restaurant_y customer_x customer_y (or 'cancel'): "
            )
            if coords_or_none is None:
                print("Order cancelled.")
                return
            coords = coords_or_none

        manager = get_order_manager()
        try:
            order = manager.create_order(*coords)
        except ValueError as exc:
            print(f"Invalid order: {exc}")
            return

        riders = self.system.riders
        before = len(riders)
        try:
            rider = find_best_rider_for_order(order)
        except RuntimeError as exc:
            manager.remove_order(order)
            print(f"Order rejected: {exc}")
            return
        added = len(riders) > before
        order.assign_to(rider.rider_id)
        rider.orders.append(order)

        route = self.planner.plan_sequence(rider.position, [order.res_pos, order.cus_pos])
        eta = route.estimated_ticks(rider.speed)
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")
        print(f"  Direct distance:       {order.distance} units")
        print(f"  New rider added:       {'yes' if added else 'no'}")
        print(f"  Assigned rider:        #{rider.rider_id}")
        print(f"  Rider speed:           {rider.speed} units/tick")
        print(f"  Estimated route:       {route.total_distance} units, ~{eta} ticks")
        print(self.display.render_map(riders, manager.active_orders(), route))

    def cmd_status(self, args: list[str]) -> None:
        """Show the system snapshot.

        Args:
            args: Unused.
        """
        print(self.display.status_text(self.system.funds, self.system.current_tick,
                                       self.system.riders))

    def cmd_orders(self, args: list[str]) -> None:
        """Show all orders.

        Args:
            args: Unused.
        """
        print(self.display.orders_text(get_order_manager().records))

    def cmd_riders(self, args: list[str]) -> None:
        """Show the status-change log of every rider.

        Args:
            args: Unused.
        """
        print(self.display.riders_log_text(self.system.riders))

    def cmd_map(self, args: list[str]) -> None:
        """Show the ASCII map.

        Args:
            args: Unused.
        """
        print(self.display.render_map(self.system.riders, get_order_manager().active_orders()))

    def cmd_step(self, args: list[str]) -> None:
        """Advance simulated time and print events that occur.

        Args:
            args: Optional number of ticks.
        """
        try:
            count = int(args[0]) if args else 1
        except ValueError:
            print("Usage: step [n]")
            return
        if not 1 <= count <= CONFIG["max_step_ticks"]:
            print(f"Number of ticks must be between 1 and {CONFIG['max_step_ticks']}.")
            return
        riders = self.system.riders
        for _ in range(count):
            before = {rider.rider_id: len(rider.log) for rider in riders}
            self.system.advance_tick()
            for rider in riders:
                for entry in rider.log[before.get(rider.rider_id, 0):]:
                    order = "" if entry["order_id"] is None else f" (order #{entry['order_id']})"
                    print(f"[tick {entry['tick']}] Rider #{rider.rider_id}: {entry['event']}{order}")
        print(f"Now at tick {self.system.current_tick}. Funds: {self.system.funds}.")

    def cmd_save(self, args: list[str]) -> None:
        """Save state to JSON.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
            print(f"State saved to {path}.")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args: list[str]) -> None:
        """Print command history.

        Args:
            args: Unused.
        """
        if not self.input.command_history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.input.command_history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: list[str]) -> None:
        """Print the help text.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop.

        Args:
            args: Unused.
        """
        self.system.stop()


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (excluding the program name).

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = list(sys.argv[1:] if argv is None else argv)
    app = DispatchApp(args[0] if args else None)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
