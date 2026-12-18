"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--state FILE] [--log-file FILE] [--log-level LEVEL]

Each iteration of the main loop is one simulated tick: the command entered is
executed, then the simulation advances one tick (riders move, pending orders
are assigned, and recruitment is checked).
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import DEFAULT_LOG_FILE, MAX_BATCH_TICKS, ORDER_FEE  # noqa: E402
import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import HELP_TEXT, InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "8x8 grid, 800x800 units. Type 'help' for commands, 'quit' to exit."
)


def setup_logging(log_file: str, level: str) -> None:
    """Configure file-based logging so the console stays clean.

    Args:
        log_file: Path of the log file.
        level: Logging level name (e.g. ``"INFO"``).
    """
    logging.basicConfig(
        filename=log_file,
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class DispatchApp:
    """Owns the subsystems and runs the interactive command loop."""

    def __init__(self, state_file=None, reader=None) -> None:
        """Initialise the system, optionally restoring saved state.

        Args:
            state_file: JSON file used to load and save state, or None.
            reader: Optional line reader (for scripted sessions).
        """
        self.system = init_system()
        self.state_file = state_file
        self.orders = OrderManager()
        self.planner = PathPlanner()
        self.display = DisplayManager()
        self.inputs = InputManager(reader=reader)
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }
        if state_file and os.path.exists(state_file):
            if self.system.load_state(state_file):
                print(f"Loaded saved state from {state_file}.")
            else:
                print(f"Warning: could not read {state_file}; starting with a fresh system.")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        print(BANNER)
        try:
            while self.system.running:
                try:
                    line = self.inputs.read_command()
                except InputError as exc:
                    print(f"Error: {exc}")
                    continue
                if line is None:
                    break
                if not line:
                    continue
                self._execute(line)
                if self.system.running:
                    self._safe_tick()
        finally:
            self._save_on_exit()

    def _execute(self, line: str) -> None:
        """Parse and run one command, reporting errors without crashing."""
        try:
            name, args = InputManager.parse_command(line)
            self._handlers[name](args)
        except InputError as exc:
            print(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - keep the session alive
            logger.exception("Command failed: %s", line)
            print("Internal error while running the command; system state preserved. See log.")
            self._recover()

    def _safe_tick(self) -> None:
        """Advance the simulation one tick, recovering from unexpected errors."""
        try:
            self.system.auto_recruit()
            self.orders.assign_pending()
            self.system.tick()
        except Exception:  # noqa: BLE001
            logger.exception("Tick failed; running consistency recovery")
            self._recover()

    def _recover(self) -> None:
        """Repair inconsistent state after an unexpected failure."""
        fixes = self.system.check_consistency()
        if fixes:
            logger.warning("Recovered %d inconsistencies", len(fixes))

    def _save_on_exit(self) -> None:
        """Persist state when a state file was configured."""
        if not self.state_file:
            return
        try:
            self.system.save_state(self.state_file)
            print(f"State saved to {self.state_file}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            print(f"Warning: could not save state: {exc}")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args) -> None:
        """Accept an order and assign it to the best rider."""
        coords = InputManager.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        if coords is None:
            print("Order cancelled.")
            return
        rx, ry, cx, cy = coords
        order = self.orders.create_order((rx, ry), (cx, cy))
        self.system.add_funds(ORDER_FEE)
        new_riders = self.system.auto_recruit()
        rider = self.orders.assign_order(order)
        if rider is None:
            print(
                f"Order #{order.id} queued: no rider is available yet "
                f"(funds {self.system.funds}, recruit threshold 300)."
            )
            return
        route = self.planner.plan_order_route((rider.x, rider.y), order)
        print(self.display.render_start_summary(order, rider, route, new_riders))

    def _cmd_status(self, _args) -> None:
        """Print funds, tick, and rider snapshot."""
        print(self.display.render_status(self.system, self.orders.pending_orders()))

    def _cmd_orders(self, _args) -> None:
        """Print every order's details."""
        print(self.display.render_orders(self.orders.history()))

    def _cmd_riders(self, _args) -> None:
        """Print the event log of every rider."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, _args) -> None:
        """Print the ASCII map of riders and orders."""
        print(self.display.render_map(self.system.riders, self.orders.history()))

    def _cmd_tick(self, args) -> None:
        """Advance the simulation by one or more extra ticks."""
        count = InputManager.parse_positive_int(args, default=1, maximum=MAX_BATCH_TICKS)
        for _ in range(count):
            self._safe_tick()
            if not self.system.running:
                break
        print(f"Advanced {count} tick(s); simulated time is now {self.system.tick_count}.")

    def _cmd_history(self, _args) -> None:
        """Print the command history."""
        print(self.inputs.render_history())

    def _cmd_help(self, _args) -> None:
        """Print the help text."""
        print(HELP_TEXT)

    def _cmd_quit(self, _args) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def parse_args(argv=None) -> argparse.Namespace:
    """Parse command-line options.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Parsed namespace with ``state``, ``log_file``, and ``log_level``.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--state", default=None,
                        help="JSON file to load on start and save on exit")
    parser.add_argument("--log-file", default=DEFAULT_LOG_FILE,
                        help=f"log file path (default: {DEFAULT_LOG_FILE})")
    parser.add_argument("--log-level", default="INFO",
                        help="logging level: DEBUG, INFO, WARNING, ERROR")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.log_file, args.log_level)
    logger.info("Dispatch simulator started")
    app = DispatchApp(state_file=args.state)
    app.run()
    logger.info("Dispatch simulator stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
