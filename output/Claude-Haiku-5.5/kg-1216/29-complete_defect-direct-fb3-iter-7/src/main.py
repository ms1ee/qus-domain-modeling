"""Command-line entry point for the food delivery dispatch simulator.

Run from the src directory (or with src on PYTHONPATH):
    python main.py [--config system_config.json] [--state dispatch_state.json] [--debug]
"""

from __future__ import annotations

import argparse
import logging
import sys

import globalvar
from display_manager import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, advance_tick

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"


def setup_logging(debug: bool) -> None:
    """Configure file logging, plus console logging when debugging.

    Args:
        debug: When True, DEBUG messages are also printed to stderr.
    """
    level = logging.DEBUG if debug else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    try:
        logging.basicConfig(level=level, filename=LOG_FILE, filemode="a", format=fmt)
    except OSError:
        logging.basicConfig(level=level, format=fmt)
    if debug:
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.DEBUG)
        console.setFormatter(logging.Formatter(fmt))
        logging.getLogger().addHandler(console)


class DispatchApp:
    """Interactive application that routes user commands to the system modules."""

    def __init__(self, config_path: str | None = None, state_path: str = DEFAULT_STATE_FILE) -> None:
        """Initialise the system and the interface components.

        Args:
            config_path: Optional JSON configuration file.
            state_path: File where the final state is saved on exit.
        """
        self.system = SystemManager(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inp = InputManager()
        self.state_path = state_path

    # ----- command handlers -------------------------------------------------

    def cmd_start(self, args: list[str]) -> None:
        """Enter an order, dispatch it, show the route and simulate until delivery."""
        coords = self.inp.resolve_order_coordinates(args)
        order = self.orders.create_order((coords[0], coords[1]), (coords[2], coords[3]))
        print(f"Order #{order.id}: restaurant {order.res_raw} -> grid center {order.res_pos}, "
              f"customer {order.cus_raw} -> grid center {order.cus_pos}")

        rider, added = self.orders.dispatch(order)
        print(f"New rider added: {'yes' if added else 'no'}")
        route = PathPlanner.full_route(rider.position, order.res_pos, order.cus_pos)
        length = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(length, rider.speed)
        print(self.display.format_route_summary(rider, order, route, length, ticks))
        print(self.display.render_map(route))

        max_ticks = int(globalvar.get_value("config")["max_delivery_ticks"])
        steps = 0
        while order.status != "completed" and steps < max_ticks:
            advance_tick()
            steps += 1
        if order.status == "completed":
            print(f"Order #{order.id} delivered at tick {order.completed_tick} | "
                  f"time taken: {order.time_taken} tick(s) | distance: {order.distance} units | "
                  f"fee: {order.fee} | efficiency: {order.efficiency:.2f} units/tick")
        else:
            print(f"Warning: order #{order.id} not completed within {max_ticks} ticks")
        print(self.display.render_map())

    def cmd_status(self, args: list[str]) -> None:
        """Show funds, riders and consistency status."""
        print(self.display.format_status(self.system.check_consistency()))

    def cmd_orders(self, args: list[str]) -> None:
        """Show details for all orders."""
        print(self.display.format_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, args: list[str]) -> None:
        """Show the status-change log for all riders."""
        print(self.display.format_rider_logs(globalvar.get_value("riders", [])))

    def cmd_map(self, args: list[str]) -> None:
        """Show the current ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args: list[str]) -> None:
        """Advance the simulation by n ticks (default 1, maximum 10000)."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("Tick count must be between 1 and 10000")
        for _ in range(count):
            advance_tick()
        print(f"Advanced {count} tick(s); now at tick {globalvar.get_value('tick', 0)}")
        print(self.display.render_map())

    def cmd_history(self, args: list[str]) -> None:
        """List previously entered commands."""
        if not self.inp.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: list[str]) -> None:
        """Show the command menu."""
        print(self.display.format_help())

    def cmd_quit(self, args: list[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)
        print("Exiting...")

    # ----- main loop --------------------------------------------------------

    def dispatch_command(self, command: str, args: list[str]) -> None:
        """Route a canonical command name to its handler."""
        handlers = {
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
        if command == "":
            return
        handlers[command](args)

    def run(self) -> int:
        """Run the interactive loop until quit, EOF or interrupt.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            try:
                line = self.inp.read_line()
                command, args = self.inp.parse(line)
                self.dispatch_command(command, args)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except ValueError as exc:
                print(f"Error: {exc}")
            except RuntimeError as exc:
                print(f"Error: {exc}")
                logger.warning("Runtime error: %s", exc)
            except Exception:  # error recovery: keep the simulator alive
                logger.exception("Unexpected error while handling input")
                print("An unexpected internal error occurred; the system state was preserved.")
        if not self.system.save_state(self.state_path):
            print(f"Warning: could not save state to {self.state_path}")
        return 0


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, set up logging and run the dispatch application.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator")
    parser.add_argument("--config", default=None, help="JSON system configuration file")
    parser.add_argument("--state", default=DEFAULT_STATE_FILE, help="file for saved state on exit")
    parser.add_argument("--debug", action="store_true", help="print debug logs to stderr")
    options = parser.parse_args(argv)

    setup_logging(options.debug)
    app = DispatchApp(config_path=options.config, state_path=options.state)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
