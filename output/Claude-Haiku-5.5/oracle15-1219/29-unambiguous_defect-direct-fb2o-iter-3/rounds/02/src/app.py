"""Application controller: command loop, dispatch flow and persistence."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import Any, Callable, Dict, List, Optional

from config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_STATE_PATH,
    LOG_PATH,
    LOGGER,
    SETTINGS,
    load_config,
    save_state,
)
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from order_model import Order
from rider import estimated_ticks
from system import SystemManager, init_system

MAX_TICKS_PER_COMMAND = 1000


def setup_logging(path: str = LOG_PATH) -> None:
    """Configure file logging; falls back to a null handler if the path is unusable.

    Args:
        path: Log file location.
    """
    handlers: List[logging.Handler] = []
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
    except OSError:
        pass
    if not handlers:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


class Application:
    """Interactive command-line front end for the dispatch simulator."""

    def __init__(
        self,
        system: SystemManager,
        orders: OrderManager,
        display: DisplayManager,
        inputs: InputManager,
        state_path: str = DEFAULT_STATE_PATH,
    ) -> None:
        """Wire the managers together and register command handlers.

        Args:
            system: System resource manager.
            orders: Order manager.
            display: Display manager.
            inputs: Input manager.
            state_path: Default file used by the ``save`` command.
        """
        self.system = system
        self.orders = orders
        self.display = display
        self.inputs = inputs
        self.state_path = state_path
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the read-evaluate-print loop until the system stops."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands, 'quit' to exit.")
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            try:
                expanded = self.inputs.expand_history(line)
                self.inputs.record(expanded)
                command, args = self.inputs.parse(expanded)
                if command:
                    self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except KeyboardInterrupt:
                print()
                break
            except Exception:  # error recovery: never crash the loop
                LOGGER.exception("Unexpected error while handling '%s'", line)
                print("An unexpected error occurred; the system state was preserved.")
                for issue in self.system.check_consistency():
                    print(f"  repaired: {issue}")
        print("Goodbye.")

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign, and show the route."""
        tokens = args
        if not tokens:
            tokens = self.inputs.read_line(
                "Restaurant x y and customer x y (4 integers, 0-800): "
            ).split()
        coords = self.inputs.parse_coordinates(tokens)
        order = self.orders.create_order(coords)

        new_rider = None
        try:
            if self.system.needs_rider():
                new_rider = self.system.recruit_rider()
            rider = self.orders.assign_best(order)
        except RuntimeError as exc:
            self.orders.cancel(order)
            print(f"Order not accepted: {exc}. Funds: {self.system.funds}.")
            return
        except Exception:
            self.orders.cancel(order)
            raise

        route = rider.route_preview()
        eta = estimated_ticks(len(route), rider.speed)
        print(self.display.render_dispatch_summary(order, rider, new_rider, route, eta))
        print(self.display.render_map([rider], [order], route=route))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot."""
        print(self.display.render_status(self.system))
        for issue in self.system.check_consistency():
            print(f"  repaired: {issue}")

    def _cmd_orders(self, args: List[str]) -> None:
        """Show every order."""
        print(self.display.render_orders(self.orders.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the complete status-change log for all riders."""
        print(self.display.render_rider_logs(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(self.system.riders, self.orders.active_orders()))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = InputManager.parse_optional_count(args, 1, MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            self.system.tick()
        self.system.check_consistency()
        active = len(self.orders.active_orders())
        done = len(self.orders.completed_orders())
        print(
            f"Advanced {count} tick(s); now at tick {self.system.tick_count}. "
            f"Active orders: {active}, completed: {done}, funds: {self.system.funds}."
        )

    def _cmd_history(self, args: List[str]) -> None:
        """List the command history."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def _cmd_save(self, args: List[str]) -> None:
        """Persist system state, rider info and order history to JSON."""
        path = args[0] if args else self.state_path
        try:
            save_state(path, self._snapshot())
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        print(self.display.help_text())

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()

    def _snapshot(self) -> Dict[str, Any]:
        """Build the full JSON-serialisable state document."""
        return {
            "settings": dict(SETTINGS),
            "system": self.system.snapshot(),
            "orders": [order.to_dict() for order in self.orders.all_orders()],
        }


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH,
                        help="JSON file with system parameters")
    parser.add_argument("--state", default=DEFAULT_STATE_PATH,
                        help="default path for the save command")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = build_arg_parser().parse_args(argv)
    setup_logging()
    load_config(args.config)
    system = init_system()
    app = Application(
        system=system,
        orders=OrderManager(),
        display=DisplayManager(),
        inputs=InputManager(),
        state_path=args.state,
    )
    try:
        app.run()
    except KeyboardInterrupt:
        print()
    LOGGER.info("Simulator stopped at tick %s", system.tick_count)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
