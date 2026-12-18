"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop processes one command and then advances the
simulation by one tick. Use ``tick N`` to advance several ticks at once.
"""

import argparse
import logging
import math
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Each command advances the simulation by one tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the four integers if none are given.
  status (s)           Show funds, riders and their states/orders.
  orders (o)           Show all orders with timing and assignment details.
  riders (r)           Show every recorded rider status change.
  map (m)              Show the ASCII map with riders and orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  check (c)            Check system state consistency and repair problems.
  save [path]          Save state to a JSON file (default simulation_state.json).
  history              List previously entered commands.
  !! / !n              Repeat the last command / command number n.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
Legend: R=rider S=restaurant C=customer #=street .=empty *=route"""


class SimulatorApp:
    """Wires the command loop to the system, display and input components."""

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        inputs: InputManager,
    ) -> None:
        """Create the application.

        Args:
            system: The core system manager.
            display: Rendering helper.
            inputs: Input reader and parser.
        """
        self.system = system
        self.display = display
        self.inputs = inputs
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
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
            "exit": self.cmd_quit,
        }

    def execute(self, line: str) -> None:
        """Dispatch one command line to its handler.

        Args:
            line: Raw command text.
        """
        command, args = self.inputs.parse(line)
        if not command:
            return
        handler = self._handlers.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def run(self) -> int:
        """Run the main loop until quit or end of input.

        Returns:
            Process exit code.
        """
        print(BANNER)
        while self.system.is_running:
            line: Optional[str]
            try:
                line = self.inputs.read_command()
            except ValueError as exc:
                print(f"Error: {exc}")
                line = ""
            if line is None:
                print()
                break
            if line:
                try:
                    self.execute(line)
                except ValueError as exc:
                    print(f"Error: {exc}")
                except Exception as exc:  # error recovery: keep the loop alive
                    logger.exception("Unexpected failure while executing command")
                    print(f"Unexpected error: {exc}. System state has been preserved.")
            if self.system.is_running:
                self.system.tick()
        print("Simulation ended.")
        return 0

    # ----- command handlers ----------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and show the assignment and route map."""
        if not args:
            raw = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            if raw is None:
                return
            args = InputManager.split_tokens(raw)
        coords = InputManager.parse_coordinates(args)
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])

        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        print(f"Order #{order.id} created at tick {order.start_time}")
        print(f"  Restaurant grid point: ({order.restaurant_x}, {order.restaurant_y})")
        print(f"  Customer grid point:   ({order.customer_x}, {order.customer_y})")
        if new_rider is not None:
            print(
                f"  New rider added: #{new_rider.rider_id} "
                f"(funds left: {self.system.funds})"
            )
        else:
            print("  No new rider added")
        if rider is None:
            print(
                "  Order is pending: no rider is available and funds are "
                "insufficient to recruit one."
            )
            return

        start = rider.position
        print(
            f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"state: {rider.status_name}"
        )
        print(f"  Speed: {rider.speed} units/tick")
        waypoints = PathPlanner.plan_route(start, [order.restaurant, order.customer])
        length = PathPlanner.route_length(start, waypoints)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        print(f"  Route length: {length} units, estimated time: {ticks} ticks")
        if len(rider.orders) > 1:
            print(
                f"  Note: {len(rider.orders) - 1} earlier order(s) are queued "
                "ahead; the estimate excludes them."
            )
        points = PathPlanner.route_points(start, waypoints)
        print("  Route map:")
        print(
            self.display.render_map(
                riders=self.system.rider_list,
                orders=self.system.active_orders(),
                route=points,
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Show system funds, riders and their states."""
        print(
            self.display.render_status(
                self.system.funds,
                self.system.current_time,
                self.system.rider_list,
                len(self.system.pending_orders),
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        print(self.display.render_orders(self.system.all_orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every rider status change record."""
        print(self.display.render_rider_logs(self.system.rider_list))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(
            self.display.render_map(
                riders=self.system.rider_list,
                orders=self.system.active_orders(),
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= steps <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        self.system.tick(steps)
        print(f"Advanced {steps} tick(s). Current tick: {self.system.current_time}")

    def cmd_check(self, args: List[str]) -> None:
        """Check and repair system state consistency."""
        issues = self.system.check_consistency()
        if not issues:
            print("System state is consistent.")
            return
        for issue in issues:
            print(f"Issue: {issue}")
        for fix in self.system.repair_state():
            print(f"Repaired: {fix}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file."""
        path = args[0] if args else "simulation_state.json"
        if self.system.save_state(path):
            print(f"State saved to {path}")
        else:
            print(f"Error: could not write {path}")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        if not self.inputs.command_history:
            print("No commands in history.")
            return
        for index, entry in enumerate(self.inputs.command_history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        import readline  # noqa: F401  (enables arrow-key history on supported systems)
    except ImportError:
        pass

    system = SystemManager(args.config)
    app = SimulatorApp(system, DisplayManager(), InputManager())
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
