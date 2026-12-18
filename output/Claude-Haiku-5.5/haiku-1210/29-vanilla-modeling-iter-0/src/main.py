"""Command-line entry point for the Food Delivery Order Dispatch simulator."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

from config import DEFAULT_STATE_FILE, load_configuration
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800). Prompts if omitted.
  status               Show system funds, riders and their orders.
  orders               Show all orders with time, distance and rider.
  riders               Show every rider's status change log.
  map                  Show the ASCII map with riders and active orders.
  tick [n]             Advance the simulation by n ticks (default 1).
  save [file]          Save state to a JSON file (default dispatch_state.json).
  history              Show command history.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s, st, o, r, m, t, h, q, ?; '!!' repeats last command, '!n' repeats entry n."""


class DispatchApp:
    """Interactive command loop tying all modules together.

    Attributes:
        system: The SystemManager holding funds and riders.
        order_manager: Tracks orders and pending dispatch.
        display: Formatting and map rendering.
        inputs: Command reader and validator.
    """

    def __init__(
        self,
        system: SystemManager,
        inputs: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
        output: Callable[[str], None] = print,
    ) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            inputs: Optional InputManager (default: stdin).
            display: Optional DisplayManager.
            output: Function used for user-facing messages.
        """
        self.system = system
        self.order_manager = OrderManager()
        self.display = display or DisplayManager()
        self.inputs = inputs or InputManager(output_func=output)
        self.out = output
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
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
        }

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        self.out("Food Delivery Order Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.cmd_quit([])
                break
            except ValueError as exc:
                self.out(f"Error: {exc}")
                continue
            if not line:
                continue
            self.dispatch(line)

    def dispatch(self, line: str) -> None:
        """Parse and execute a single command with error recovery.

        Args:
            line: Command line text.
        """
        try:
            name, args = self.inputs.parse_command(line)
        except ValueError as exc:
            self.out(f"Error: {exc}")
            return
        try:
            self.handlers[name](args)
        except ValueError as exc:
            self.out(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - keep the simulator running
            logger.exception("Unexpected failure while running '%s'", name)
            self.out("Unexpected internal error; the system state has been preserved.")

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed and show the assigned route."""
        coords = self.inputs.read_order_coordinates(args)
        if coords is None:
            self.out("Order cancelled.")
            return
        rx, ry, cx, cy = coords
        result = self.system.submit_order(self.order_manager, (rx, ry), (cx, cy))
        order = result["order"]
        rider = result["rider"]
        self.out(f"Order #{order.id} created.")
        self.out(f"Restaurant grid point: {order.restaurant_pos}")
        self.out(f"Customer grid point: {order.customer_pos}")
        if result["recruited"]:
            self.out(f"New rider added: yes ({result['recruited_count']} recruited, "
                     f"funds now {self.system.funds})")
        else:
            self.out("New rider added: no")
        if rider is None:
            self.out("No rider available; the order remains pending until a rider is available.")
            return
        self.out(f"Assigned to rider {rider.rider_id}.")
        self.out(self.display.render_route(rider, order))

    def cmd_status(self, args: List[str]) -> None:
        """Show a snapshot of funds, riders and their orders."""
        self.out(self.display.format_status(
            self.system.funds, self.system.riders, self.system.current_tick))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for every order."""
        self.out(self.display.format_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status change history of every rider."""
        self.out(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map of riders and active orders."""
        self.out(self.display.render_map(self.system.riders, self.order_manager.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock.

        Args:
            args: Optional tick count.

        Raises:
            ValueError: If the count is not a valid integer.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError as exc:
                raise ValueError("Tick count must be an integer") from exc
            if not 1 <= steps <= 10000:
                raise ValueError("Tick count must be between 1 and 10000")
        for _ in range(steps):
            tick = self.system.tick()
            for issue in self.system.verify_consistency():
                self.out(f"Warning: {issue}")
            assigned, recruited = self.system.process_pending(self.order_manager)
            for order, rider in assigned:
                self.out(f"[tick {tick}] Order #{order.id} assigned to rider {rider.rider_id}")
            if recruited:
                self.out(f"[tick {tick}] {recruited} rider(s) recruited; funds {self.system.funds}")
            for order in self.order_manager.orders_completed_at(tick):
                self.out(f"[tick {tick}] Order #{order.id} delivered by rider {order.rider_id} "
                         f"(took {order.time_taken} tick(s))")
        self.out(f"Advanced {steps} tick(s); current tick {self.system.current_tick}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save state to a JSON file.

        Args:
            args: Optional destination file name.
        """
        path = args[0] if args else DEFAULT_STATE_FILE
        self.system.save_state(path)
        self.out(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show executed command history."""
        if not self.inputs.command_history:
            self.out("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.command_history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False
        import globalvar
        globalvar.set_value("is_running", False)
        self.out("Goodbye.")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser.

    Returns:
        Configured ArgumentParser.
    """
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", help="Path to a JSON configuration file.")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config = load_configuration(args.config)
    system = init_system(config)
    app = DispatchApp(system)
    try:
        app.run()
    except Exception:  # noqa: BLE001
        logger.exception("Fatal error in dispatch simulator")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
