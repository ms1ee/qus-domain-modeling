"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config path/to/config.json]

Each loop iteration reads one command. The simulated clock advances by
ticks: ``start`` runs the simulation until the new order is delivered, and
``tick`` advances it manually.
"""

import argparse
import logging
import os
import sys
from typing import List

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

WELCOME = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Grid: 800x800 units, 8x8 cells of 100 units."
)
DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_MANUAL_TICKS = 10000


class Dispatcher:
    """Routes parsed commands to handlers."""

    def __init__(self, system: SystemManager, display: DisplayManager, inp: InputManager) -> None:
        """Bind the system, display and input components.

        Args:
            system: The system manager.
            display: Output formatter.
            inp: Input parser and history.
        """
        self.system = system
        self.display = display
        self.inp = inp

    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        print(WELCOME)
        while self.system.is_running():
            try:
                line = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                name, args = self.inp.parse_command(line)
                if name == "quit":
                    self.system.shutdown()
                    break
                handler = getattr(self, f"cmd_{name}")
                handler(args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the session alive
                logger.exception("Command '%s' failed", line)
                print(f"Error: {exc}. System state preserved; please try again.")
        print("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order and run the simulation until it is delivered.

        Args:
            args: Four coordinates, or empty to be prompted.
        """
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            coords = self.inp.parse_coordinates(
                self.inp.prompt("Enter restaurant_x restaurant_y customer_x customer_y: ").replace(",", " ").split()
            )
        result = self.system.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        order = result["order"]
        rider = result["rider"]
        if rider is None:
            print(
                f"Order #{order.id} queued: no rider available (funds {self.system.funds}). "
                "It will be assigned when a rider can be recruited (use 'tick')."
            )
            return
        ticks = self.system.run_until_order_completed(order)
        print(self.display.format_start_result(order, result["new_riders"], rider, ticks))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, riders and their order lists.

        Args:
            args: Unused.
        """
        print(self.display.format_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders.

        Args:
            args: Unused.
        """
        print(self.display.format_orders(globalvar.get_value("orders")))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded status change of all riders.

        Args:
            args: Unused.
        """
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders.

        Args:
            args: Unused.
        """
        active = [order for order in globalvar.get_value("orders") if order.status != "completed"]
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.
        """
        count = self.inp.parse_positive_int(args, default=1, maximum=MAX_MANUAL_TICKS)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current time: {self.system.time}. "
              f"Pending orders: {self.system.pending_order_count()}.")

    def cmd_check(self, args: List[str]) -> None:
        """Run system state consistency checks.

        Args:
            args: Unused.
        """
        issues = self.system.check_consistency()
        if issues:
            print("Consistency issues found:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("System state is consistent.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system snapshot to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.save_state(path)
        print(f"State saved to {os.path.abspath(path)}")

    def cmd_history(self, args: List[str]) -> None:
        """Show executed commands.

        Args:
            args: Unused.
        """
        if not self.inp.history:
            print("History is empty.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Show command help.

        Args:
            args: Unused.
        """
        print(self.display.format_help())


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Argument list without the program name.

    Returns:
        Parsed namespace with ``config``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON configuration file")
    return parser.parse_args(argv)


def configure_logging() -> None:
    """Configure logging; level may be set with DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit code.
    """
    configure_logging()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    system = init_system(args.config)
    dispatcher = Dispatcher(system, DisplayManager(), InputManager())
    dispatcher.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
