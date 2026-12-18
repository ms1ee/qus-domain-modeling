"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [--config config.json] [--debug]``. Type
``help`` at the prompt to see the available commands.
"""

import argparse
import logging
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:  # Command history and line editing where available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    pass

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from path_planner import path_length  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch.main")

BANNER = "Food Delivery Order Dispatch System - type 'help' for commands."

HELP_TEXT = """Commands:
  start [rx ry cx cy]   Create an order (restaurant then customer, 0-1000).
  status                Show funds, time and every rider's status.
  orders                Show all orders with timing and assignment.
  riders                Show every rider's status-change history.
  map                   Show the ASCII map with riders and orders.
  tick [n]              Advance simulated time by n ticks (default 1).
  save [file]           Save state to JSON (default dispatch_state.json).
  history               Show recent commands.
  help                  Show this help.
  quit | exit           Leave the program.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick w=save
           h/?=help q/x=quit, !! repeats the previous command."""


class App:
    """Interactive command loop that connects input, system and display."""

    def __init__(self, system_manager, inputs=None):
        """Create the application.

        Args:
            system_manager: Initialised :class:`system.SystemManager`.
            inputs: Optional :class:`input_manager.InputManager`.
        """
        self.system = system_manager
        self.display = DisplayManager(system_manager)
        self.inputs = inputs or InputManager()
        self._commands = {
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
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the read-execute loop until the system stops or input ends."""
        print(BANNER)
        while self.system.running:
            try:
                line = input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.execute(line)
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run one command line, reporting errors gracefully.

        Args:
            line: Raw user input.
        """
        try:
            expanded = self.inputs.expand(line)
            self.inputs.record(expanded)
            command, args = self.inputs.split(expanded)
            if command is None:
                return
            self._commands[command](args)
        except InputError as exc:
            print(f"Error: {exc}")
        except Exception:  # noqa: BLE001 - keep the session alive
            logger.exception("command failed: %s", line)
            print("Error: internal failure. The system state was preserved.")

    def cmd_start(self, args) -> None:
        """Create an order and show the dispatch result and route map.

        Args:
            args: Optional four coordinate tokens. If absent, they are
                requested interactively.
        """
        coords = self._read_order_coordinates(args)
        if coords is None:
            print("Order cancelled.")
            return
        rx, ry, cx, cy = coords
        result = self.system.submit_order((rx, ry), (cx, cy))
        order = result["order"]
        print(f"Order {order.id}")
        print(f"Restaurant grid point: ({order.res_pos[0]}, {order.res_pos[1]})")
        print(f"Customer grid point: ({order.cus_pos[0]}, {order.cus_pos[1]})")
        if result["new_rider"]:
            rider = result["rider"]
            print(
                f"New rider added: rider {rider.rider_id} "
                f"(cost {self.system.config['recruit_cost']}, "
                f"funds now {self.system.funds})"
            )
        else:
            print("No new rider added.")
        rider = result["rider"]
        if rider is None:
            print(
                "Order is pending: no rider is available "
                f"(funds {self.system.funds})."
            )
            return
        print(
            f"Assigned to rider {rider.rider_id} "
            f"(status {rider.state}, active orders {len(rider.active_orders())})"
        )
        route = rider.projected_route(order)
        length = path_length(route)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        print(
            f"Speed: {rider.speed} units/tick, route length: {length} units, "
            f"estimated time: {ticks} ticks"
        )
        print(self.display.render_map(route=route, orders=[order]))

    def cmd_status(self, args) -> None:
        """Print the system status and any consistency issues.

        Args:
            args: Ignored.
        """
        print(self.display.status_text())
        issues = self.system.check_consistency()
        if issues:
            print("Consistency issues:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_orders(self, args) -> None:
        """Print the table of all orders.

        Args:
            args: Ignored.
        """
        print(self.display.orders_text())

    def cmd_riders(self, args) -> None:
        """Print the status-change history of every rider.

        Args:
            args: Ignored.
        """
        print(self.display.riders_text())

    def cmd_map(self, args) -> None:
        """Print the ASCII map of riders and active orders.

        Args:
            args: Ignored.
        """
        print(self.display.render_map())

    def cmd_tick(self, args) -> None:
        """Advance simulated time and report completed deliveries.

        Args:
            args: Optional number of ticks (1-10000).

        Raises:
            InputError: If the tick count is invalid.
        """
        steps = 1
        if args:
            steps = InputManager.parse_int(args[0], "tick count")
            if not 1 <= steps <= 10000:
                raise InputError("tick count must be between 1 and 10000.")
        for _ in range(steps):
            before = {order.id for order in self.system.orders.completed_orders()}
            self.system.tick()
            for order in self.system.orders.completed_orders():
                if order.id in before:
                    continue
                print(
                    f"t={self.system.time}: order {order.id} delivered by rider "
                    f"{order.rider_id} (time taken {order.time_taken}, "
                    f"efficiency {order.efficiency:.2f} units/tick)"
                )
        print(f"Simulated time: {self.system.time}")

    def cmd_save(self, args) -> None:
        """Save the current state to a JSON file.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            print(f"Error: could not save state: {exc}")
            return
        print(f"State saved to {path}")

    def cmd_history(self, args) -> None:
        """Print recently executed commands.

        Args:
            args: Ignored.
        """
        if not self.inputs.history:
            print("No commands in history.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args) -> None:
        """Print the command reference.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.system.stop()

    def _read_order_coordinates(self, args):
        """Return validated order coordinates from arguments or prompts.

        Args:
            args: Coordinate tokens supplied on the command line.

        Returns:
            List of four integers, or None if the user cancelled.
        """
        if args:
            try:
                return InputManager.parse_coordinates(args)
            except InputError as exc:
                print(f"Error: {exc}")
                return None
        prompt = (
            "Enter restaurant x y and customer x y (0-1000, blank to cancel): "
        )
        while True:
            raw = input(prompt).strip()
            if not raw:
                return None
            tokens = raw.replace(",", " ").split()
            try:
                return InputManager.parse_coordinates(tokens)
            except InputError as exc:
                print(f"Error: {exc}")


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=BANNER)
    parser.add_argument(
        "--config",
        default="config.json",
        help="JSON file with system parameters (optional).",
    )
    parser.add_argument(
        "--debug", action="store_true", help="Enable debug logging."
    )
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system_manager = init_system(options.config)
    app = App(system_manager)
    app.run()
    globalvar.set_value("running", False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
