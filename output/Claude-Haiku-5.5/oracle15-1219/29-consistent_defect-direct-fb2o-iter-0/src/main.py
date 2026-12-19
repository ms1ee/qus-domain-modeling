"""Command-line entry point for the Food Delivery Order Dispatch System.

Each iteration of the main loop is one simulation tick: the user's command is
executed and then the simulation advances by one tick (riders move and pending
orders are dispatched). The ``wait N`` command advances N ticks at once.
"""

import argparse
import json
import logging
import sys
from typing import Any, Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, find_rider, init_system

logger = logging.getLogger("dispatch.main")

WELCOME = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Each command advances the simulation by one tick."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-1000)
  status              [st] Show funds, riders and their active orders
  orders              [o]  Show all orders with timing and assigned rider
  riders              [r]  Show every rider status change log
  map                 [m]  Show the ASCII map with riders and active orders
  wait [n]            [w]  Advance the simulation n ticks (default 1)
  save [file]         Save state as JSON (default dispatch_state.json)
  history             [hist] List previous commands
  !! / !n                  Repeat last command / history entry n
  help                [h]  Show this help
  quit | exit         [q]  Exit the program"""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(
        self,
        config: Optional[Dict[str, Any]] = None,
        input_manager: Optional[InputManager] = None,
        output: Callable[..., None] = print,
    ) -> None:
        """Initialise the system state and the collaborating managers.

        Args:
            config: Optional system parameter overrides.
            input_manager: Custom input handler (defaults to a new one).
            output: Callable used to emit text (defaults to ``print``).
        """
        init_system(config)
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = input_manager or InputManager()
        self.out = output
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "tick": self.cmd_wait,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        self.out(WELCOME)
        while self.system.is_running():
            try:
                raw = self.inputs.read_line("dispatch> ")
            except EOFError:
                self.out("")
                break
            except KeyboardInterrupt:
                self.out("")
                break
            try:
                line = self.inputs.expand(raw)
                self.inputs.remember(line)
                command, args = self.inputs.parse(line)
                if command:
                    handler = self.handlers.get(command)
                    if handler is None:
                        raise InputError(f"unknown command '{command}' (type 'help')")
                    handler(args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the system running
                logger.exception("Unexpected failure while handling command")
                self.out(f"Error: {exc}. System state preserved.")
            if self.system.is_running():
                self.advance(1)

    def advance(self, ticks: int) -> None:
        """Advance the simulation by ``ticks`` and dispatch pending orders."""
        for _ in range(ticks):
            self.system.tick()
            self.orders.dispatch_pending()

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and show assignment details and the route map."""
        tokens = args
        if not tokens:
            line = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            )
            tokens = line.replace(",", " ").split()
        coords = self.inputs.parse_coordinates(tokens)
        order, new_rider = self.orders.create_order(coords)
        if order.status == "pending" or order.rider_id is None:
            self.out(f"Order {order.id} is pending: no rider is available and funds are insufficient.")
            return
        rider = find_rider(order.rider_id)
        if rider is None:  # pragma: no cover - defensive
            self.out("Assignment failed: assigned rider not found.")
            return
        route = self.orders.route_for(rider, order)
        eta = self.orders.eta_ticks(rider, order)
        self.out(self.display.render_order_result(
            order, rider, new_rider is not None, route, rider.speed, eta))

    def cmd_status(self, _args: List[str]) -> None:
        """Show system funds and every rider's status."""
        self.out(self.display.render_status(self.system.funds(), self.system.riders()))

    def cmd_orders(self, _args: List[str]) -> None:
        """Show the full order list."""
        self.out(self.display.render_orders(globalvar.get_value("orders") or []))

    def cmd_riders(self, _args: List[str]) -> None:
        """Show the status-change log for every rider."""
        self.out(self.display.render_rider_log(self.system.riders()))

    def cmd_map(self, _args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(
            riders=self.system.riders(),
            orders=self.orders.active_orders(),
        ))

    def cmd_wait(self, args: List[str]) -> None:
        """Advance the simulation by N ticks."""
        count = self.inputs.parse_count(args)
        self.advance(count)
        self.out(f"Advanced {count} tick(s); now at tick {self.system.tick_count()}.")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not write '{path}': {exc}") from None
        self.out(f"State saved to {path}.")

    def cmd_history(self, _args: List[str]) -> None:
        """List previously entered commands with their numbers."""
        if not self.inputs.history:
            self.out("No history.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameter overrides from a JSON file.

    Raises:
        SystemExit: If the file cannot be read or is not a JSON object.
    """
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot load configuration '{path}': {exc}")
    if not isinstance(data, dict):
        raise SystemExit("Configuration file must contain a JSON object.")
    return data


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file overriding system parameters")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Returns:
        Process exit code (0 on normal exit).
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config(args.config) if args.config else None
    app = DispatchApp(config=config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
