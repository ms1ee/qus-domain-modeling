"""Command-line entry point for the food delivery dispatch simulator.

Each command line is one interaction with the simulator. The ``tick``
command advances simulated time (one tick per unit), which moves riders
along the street grid and completes orders.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable

from constants import MAP_SIZE
from display import DisplayManager
from globalvar import get_value
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 10000
DEFAULT_SAVE_PATH = "dispatch_state.json"


class DispatchApp:
    """Interactive command loop tying together system, display and input.

    Attributes:
        system: The SystemManager controlling the simulation.
        display: Output formatter.
        inputs: Input parser and history.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        inputs: InputManager,
    ) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            display: DisplayManager instance.
            inputs: InputManager instance.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
        self._handlers: dict[str, Callable[[list[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the read-execute loop until the system stops or input ends."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            try:
                line = self.inputs.expand_shortcut(raw)
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            self.inputs.record(line)
            try:
                self.execute(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. The system state was kept; try again.")
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Dispatch one command line to its handler.

        Args:
            line: Command text.
        """
        command, args = self.inputs.parse(line)
        if command is None:
            print(f"Unknown command '{args[0]}'. Type 'help' for the command list.")
            return
        if command == "":
            return
        self._handlers[command](args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: list[str]) -> None:
        """Create an order from four coordinates and assign a rider.

        Args:
            args: Optional ``[rx, ry, cx, cy]``; prompted when omitted.
        """
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        result = self.system.submit_order(restaurant, customer)
        order = result.order
        print(f"Order #{order.id} created at {self.system.time=}".replace("self.system.time=", "t="))
        print(f"  Restaurant grid point: ({order.restaurant_pos[0]}, {order.restaurant_pos[1]})")
        print(f"  Customer grid point:   ({order.customer_pos[0]}, {order.customer_pos[1]})")
        if result.new_rider_added:
            ids = ", ".join(f"#{rid}" for rid in result.new_rider_ids)
            print(f"  New rider added: yes ({ids})")
        else:
            print("  New rider added: no")

        rider = result.rider
        if rider is None:
            print("  No rider available; the order is pending.")
            return

        print(f"  Assigned to rider #{rider.rider_id} (state: {rider.state_name})")
        points = PathPlanner.plan_route(rider.location, rider.remaining_stops())
        ticks = PathPlanner.ticks_for_route(points, rider.speed)
        print(self.display.render_route(rider, points, ticks))

    def cmd_status(self, args: list[str]) -> None:
        """Show funds, rider states and assigned orders."""
        print(
            self.display.render_status(
                self.system.funds, self.system.riders, self.system.time
            )
        )

    def cmd_orders(self, args: list[str]) -> None:
        """Show details for all orders."""
        print(self.display.render_orders(self.system.orders.history))

    def cmd_riders(self, args: list[str]) -> None:
        """Show every recorded status change for all riders."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: list[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self.system.orders.history if o.status != "completed"]
        print(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by ``n`` ticks (default 1).

        Args:
            args: Optional number of ticks.
        """
        steps = 1
        if args:
            steps = InputManager.parse_int(args[0], "ticks", 1, MAX_TICKS_PER_COMMAND)
        events = self.system.tick(steps)
        print(f"Advanced {steps} tick(s); now at t={self.system.time}.")
        print(self.display.render_events(events))

    def cmd_check(self, args: list[str]) -> None:
        """Verify system state consistency and report problems."""
        problems = self.system.check_consistency()
        if not problems:
            print("System state is consistent.")
            return
        print("Consistency problems found:")
        for problem in problems:
            print(f"  - {problem}")

    def cmd_save(self, args: list[str]) -> None:
        """Save system state to a JSON file.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Error: could not save state to '{path}': {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args: list[str]) -> None:
        """Show the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: list[str]) -> None:
        """Show the command reference."""
        print(self.display.render_help())

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop."""
        self.system.running = False


def main(argv: list[str] | None = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity written to stderr",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system = init_system()
    if args.config:
        try:
            system.load_config(args.config)
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration ({exc}); using defaults.")

    app = DispatchApp(system, DisplayManager(), InputManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
