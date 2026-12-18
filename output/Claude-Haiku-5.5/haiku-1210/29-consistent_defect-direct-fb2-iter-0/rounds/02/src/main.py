"""Command-line entry point for the food delivery dispatch simulator.

Each loop iteration reads one command. Simulated time advances in ticks: the
``tick [n]`` command runs n simulation steps (rider movement, recruitment and
dispatch of pending orders) and increments the global clock by n.
"""

import argparse
import logging
import sys
from typing import List, Optional, Sequence

import globalvar
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager
from system import (
    SystemManager,
    apply_config,
    init_system,
    load_config,
    save_state,
)

logger = logging.getLogger("dispatch")


def advance_time(system: SystemManager, orders: OrderManager, ticks: int) -> List[str]:
    """Advance the simulation by ``ticks`` units of time.

    Each tick: increment the clock, recruit riders if needed, dispatch pending
    orders, move every rider, and verify system consistency. A failure in one
    rider's movement is logged and does not stop the other riders.

    Args:
        system: System manager.
        orders: Order manager.
        ticks: Number of ticks to simulate.

    Returns:
        Consistency issues found and repaired during the run.
    """
    issues: List[str] = []
    for _ in range(ticks):
        globalvar.set_value("current_tick", globalvar.get_value("current_tick", 0) + 1)
        system.maybe_recruit(len(orders.pending_orders()))
        orders.dispatch_pending()
        for rider in list(system.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider %s failed to move; state preserved", rider.rider_id)
        issues.extend(system.check_consistency())
    return issues


class DispatchApp:
    """Interactive command loop tying together all modules."""

    def __init__(
        self,
        system: SystemManager,
        orders: OrderManager,
        display: DisplayManager,
        inp: InputManager,
        save_path: Optional[str] = None,
    ) -> None:
        """Create the application.

        Args:
            system: System manager.
            orders: Order manager.
            display: Display manager.
            inp: Input manager.
            save_path: Optional file to save the state to on exit.
        """
        self.system = system
        self.orders = orders
        self.display = display
        self.inp = inp
        self.save_path = save_path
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
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the system stops or input ends."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                parsed = self.inp.read_command()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            except CommandError as exc:
                print(f"Error: {exc}")
                continue
            if parsed is None:
                continue
            name, args = parsed
            try:
                self._handlers[name](args)
            except CommandError as exc:
                print(f"Error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # keep the program alive on unexpected faults
                logger.exception("Unexpected error while running '%s'", name)
                print("An unexpected error occurred; system state has been preserved.")
            issues = self.system.check_consistency()
            for issue in issues:
                print(f"Warning (auto-repaired): {issue}")

        if self.save_path:
            try:
                save_state(self.save_path)
                print(f"State saved to {self.save_path}")
            except OSError as exc:
                print(f"Error: could not save state: {exc}")
        print("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Submit a new order and show the assignment and route."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            print("Enter order coordinates (0-1000):")
            coords = self.inp.prompt_coordinates()
            if coords is None:
                print("Order cancelled.")
                return
        result = self.orders.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        print(
            self.display.format_submission(
                result, self.system.riders, self.orders.active_orders()
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Show funds and the status of every rider."""
        print(
            self.display.format_status(
                self.system.funds, self.system.riders, len(self.orders.pending_orders())
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        print(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status change log for all riders."""
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time by one or more ticks."""
        count = InputManager.parse_tick_count(args)
        advance_time(self.system, self.orders, count)
        print(
            f"Advanced {count} tick(s). Current tick: {globalvar.get_value('current_tick', 0)}"
        )

    def cmd_history(self, args: List[str]) -> None:
        """Show the numbered command history."""
        if not self.inp.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"  {index:>3}: {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        print(self.display.format_help())

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save", help="JSON file to save state to on exit")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    init_system()
    if args.config:
        try:
            apply_config(load_config(args.config))
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load config ({exc}); using defaults.")
            init_system()

    system = SystemManager()
    orders = OrderManager(system)
    app = DispatchApp(system, orders, DisplayManager(), InputManager(), args.save)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
