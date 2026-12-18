"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config FILE] [--debug]``.
"""

import argparse
import logging
import sys
from typing import List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system
from config import CONFIG

logger = logging.getLogger("dispatch.main")


class DispatchApp:
    """Interactive application wiring the managers together.

    Attributes:
        system: SystemManager holding riders, orders and funds.
        display: DisplayManager used for all output formatting.
        inp: InputManager handling parsing and history.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialize the system and the user interface components.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system: SystemManager = init_system(config_path)
        self.display = DisplayManager()
        self.inp = InputManager()
        self.handlers = {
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
        """Run the interactive main loop until the system stops."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running:
            try:
                raw = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            try:
                line = self.inp.expand_history(raw)
                command, args = self.inp.parse(line)
                self.inp.record(line)
                self.handlers[command](args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Unexpected failure: %s", exc)
                print("An internal error occurred. Checking system state...")
                for issue in self.system.check_consistency():
                    print(f"  Recovered: {issue}")
        print("Goodbye.")

    def cmd_start(self, args: List[str]) -> None:
        """Place an order and simulate it until delivery.

        Args:
            args: Either four coordinates or none (interactive prompt).
        """
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            coords = self.inp.prompt_coordinates()
        rx, ry, cx, cy = coords
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        print(f"Order #{order.id}")
        print(f"  Restaurant grid point: {order.res_pos}")
        print(f"  Customer grid point:   {order.cus_pos}")
        print("  New rider added" if result["new_rider"]
              else "  No new rider added")
        if order.rider_id is None:
            print("  No rider available (insufficient funds). Order is pending.")
            return
        rider = self.system.get_rider(order.rider_id)
        print(f"  Assigned to rider #{rider.rider_id} "
              f"(speed {rider.speed} units/tick)")
        path, ticks = self.system.run_order_to_completion(order)
        print(self.display.render_map(riders=[rider], orders=[order],
                                      route=path))
        if order.status == "completed":
            print(f"  Delivered in {ticks} ticks, distance "
                  f"{order.distance:.0f} units, efficiency "
                  f"{order.efficiency:.2f} units/tick.")
        else:
            print(f"  Order not completed after {ticks} ticks "
                  f"(status: {order.status}).")

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        print(self.display.format_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details of all orders."""
        print(self.display.format_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change history of all riders."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in self.system.order_manager.orders
                  if o.status != "completed"]
        print(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks.
        """
        count = self.inp.parse_positive_int(args, default=1, upper=10000)
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Time is now "
              f"{self.system.current_time}, funds {self.system.funds}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """List executed commands with their numbers."""
        if not self.inp.command_history:
            print("No commands yet.")
            return
        for index, line in enumerate(self.inp.command_history, start=1):
            print(f"  {index}: {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(self.inp.help_text())

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.is_running = False


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, configure logging and run the application.

    Args:
        argv: Argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="JSON file overriding system parameters")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    app = DispatchApp(options.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
