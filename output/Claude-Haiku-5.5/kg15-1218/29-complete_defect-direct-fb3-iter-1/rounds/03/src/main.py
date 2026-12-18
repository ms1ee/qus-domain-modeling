"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py`` (add ``--debug`` for verbose logging).
"""

from __future__ import annotations

import logging
import math
import sys

import data_store
import globalvar
from display import DisplayManager
from input_manager import COORD_LABELS, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import RECRUIT_THRESHOLD, init_system

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_CALL = 10000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Enter an order (restaurant and customer, 0-800). Prompts if omitted.
  status (st)          Show system funds, riders and their orders.
  orders (o)           Show details of all orders.
  riders (r)           Show every rider status change log entry.
  map (m)              Show the ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file] (sv)     Save state to a JSON file (default dispatch_state.json).
  history (h)          Show command history.
  help (?)             Show this help.
  quit (q) / exit (e)  Exit the program.
Shortcuts: !! repeats the last command, !n repeats history entry n."""


def path_length(points: list[tuple[int, int]]) -> int:
    """Return the Manhattan length of a waypoint chain."""
    return PathPlanner.path_length(points)


class DispatchApp:
    """Interactive command loop tying together all system modules."""

    def __init__(self) -> None:
        """Initialize the system, managers and command table."""
        self.system = init_system()
        self.orders = OrderManager()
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
            "exit": self.cmd_quit,
        }

    def run(self) -> int:
        """Run the main command loop until the user quits.

        Returns:
            Process exit code.
        """
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                line = self.inputs.expand(raw)
                if not line:
                    continue
                self.inputs.record(line)
                self.execute(line)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Unexpected error while executing command")
                print("Unexpected internal error; system state has been preserved.")
        print("Goodbye.")
        return 0

    def execute(self, line: str) -> None:
        """Dispatch a command line to its handler.

        Args:
            line: Command line text.
        """
        command, args = InputManager.parse_command(line)
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def _prompt_coordinates(self) -> list[int] | None:
        """Interactively ask for the four coordinates.

        Returns:
            List of four integers, or None if the user cancelled.
        """
        print("Enter coordinates in the range 0-800 (type 'cancel' to abort).")
        values: list[int] = []
        for label in COORD_LABELS:
            while True:
                raw = self.inputs.read_line(f"  {label}: ")
                if raw.lower() in ("cancel", "q"):
                    return None
                try:
                    values.append(InputManager.parse_coordinate(raw, label))
                    break
                except ValueError as exc:
                    print(f"  Invalid input: {exc}")
        return values

    def cmd_start(self, args: list[str]) -> None:
        """Create and assign a new order.

        If no rider exists and funds are below the recruit threshold, the
        first rider is bootstrapped so that the simulation can start.

        Args:
            args: Optional ``rx ry cx cy`` coordinates.
        """
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self._prompt_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return

        res_input = (coords[0], coords[1])
        cus_input = (coords[2], coords[3])
        order = self.orders.create_order(res_input, cus_input)

        recruited = self.system.try_recruit()
        if recruited is None and not self.system.riders:
            recruited = self.system.create_rider()
            print(f"Bootstrap: no riders exist, rider #{recruited.rider_id} started.")
        rider = self.orders.assign_order(order)
        if rider is None:
            order.cancel()
            print(
                f"No rider available for order #{order.id} "
                f"(funds {self.system.funds}, recruiting needs {RECRUIT_THRESHOLD})."
            )
            return

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(
            f"  Restaurant input ({res_input[0]},{res_input[1]}) -> grid center {order.res_pos}"
        )
        print(
            f"  Customer input   ({cus_input[0]},{cus_input[1]}) -> grid center {order.cus_pos}"
        )
        if recruited is not None:
            print(f"  New rider #{recruited.rider_id} added (funds now {self.system.funds}).")
        else:
            print(f"  No new rider added (funds {self.system.funds}).")
        print(f"  Assigned to rider #{rider.rider_id}.")

        waypoints = [rider.position]
        waypoints += PathPlanner.plan(rider.position, order.res_pos)
        waypoints += PathPlanner.plan(order.res_pos, order.cus_pos)
        distance = path_length(waypoints)
        print("  " + self.display.format_route_summary(rider, order, distance))
        print(
            self.display.render_map(
                riders=self.system.riders,
                restaurants=[order.res_pos],
                customers=[order.cus_pos],
                route=waypoints,
            )
        )

    def cmd_status(self, args: list[str]) -> None:
        """Print the system status snapshot."""
        print(f"Tick: {self.system.tick_count}")
        print(self.display.format_status(self.system.funds, self.system.riders))

    def cmd_orders(self, args: list[str]) -> None:
        """Print details of all orders."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: list[str]) -> None:
        """Print the status change log of all riders."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: list[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = self.orders.active_orders()
        print(
            self.display.render_map(
                riders=self.system.riders,
                restaurants=[o.res_pos for o in active],
                customers=[o.cus_pos for o in active],
            )
        )

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks.

        Raises:
            ValueError: If the tick count is invalid.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
            if not 1 <= count <= MAX_TICKS_PER_CALL:
                raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_CALL}")
        for _ in range(count):
            self.system.tick()
        completed = len(self.orders.completed_orders())
        print(
            f"Advanced {count} tick(s). Current tick: {self.system.tick_count}. "
            f"Completed orders: {completed}."
        )

    def cmd_save(self, args: list[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            saved = data_store.save_state(path)
            print(f"State saved to {saved}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")

    def cmd_history(self, args: list[str]) -> None:
        """Print the command history."""
        history = self.inputs.history
        if not history:
            print("History is empty.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: list[str]) -> None:
        """Print the command help text."""
        print(HELP_TEXT)

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else argv
    level = logging.DEBUG if "--debug" in args else logging.WARNING
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
