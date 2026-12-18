"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--state-file FILE] [--debug]

Each iteration of the main loop advances the simulated clock by one tick
before the next command is read.
"""

import argparse
import logging
import sys

import config
import globalvar
import order as order_module
import system as system_module
from display_manager import DisplayManager
from input_manager import InputManager

LOGGER = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands. Coordinates are integers 0-800."
)


class DispatchApp:
    """Interactive command loop that wires all modules together.

    Attributes:
        system: The ``SystemManager``.
        orders: The ``OrderManager``.
        display: The ``DisplayManager``.
        inp: The ``InputManager``.
        state_file: Default path used by the ``save`` command.
    """

    def __init__(self, state_file=DEFAULT_STATE_FILE):
        """Initialise all subsystems.

        Args:
            state_file: Default destination for the ``save`` command.
        """
        self.system = system_module.init_system()
        self.orders = order_module.OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager()
        self.state_file = state_file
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

    def run(self):
        """Run the main loop until the user quits or input ends."""
        print(BANNER)
        while globalvar.get_value("system_running", False):
            self._safe_advance(1)
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except ValueError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # Error recovery: keep the session alive.
                LOGGER.exception("Command failed: %s", line)
                print(f"Unexpected error: {exc}. Attempting state repair.")
                self.system.check_consistency(repair=True)
        print("Simulation ended.")

    def execute(self, line):
        """Parse and dispatch one command line.

        Args:
            line: Raw command text.
        """
        command, args = self.inp.parse_command(line)
        if not command:
            return
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    def _safe_advance(self, count):
        """Advance the clock, catching and recovering from unexpected errors."""
        try:
            self.advance(count)
        except Exception as exc:  # Error recovery for the simulation loop.
            LOGGER.exception("Simulation step failed")
            print(f"Simulation error: {exc}. State was repaired.")
            self.system.check_consistency(repair=True)

    def advance(self, count):
        """Advance the simulation by ``count`` ticks and print notifications.

        Args:
            count: Number of ticks to simulate.
        """
        for _ in range(count):
            report = self.orders.step()
            tick = globalvar.get_value("tick", 0)
            for rider in report["new_riders"]:
                print(
                    f"[t={tick}] New rider #{rider.rider_id} recruited "
                    f"(funds {self.system.funds})."
                )
            for done in report["completed"]:
                print(
                    f"[t={tick}] Order #{done.id} delivered by rider "
                    f"#{done.rider_id} in {done.time_taken} ticks."
                )

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args):
        """Create an order: ``start rx ry cx cy`` (prompts when no args)."""
        if not args:
            args = self.inp.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.inp.parse_coordinates(args)
        result = self.orders.submit((coords[0], coords[1]), (coords[2], coords[3]))
        order = result["order"]
        rider = result["rider"]
        route = rider.plan_route_for(order) if rider is not None else None
        print(self.display.render_assignment(result, route))

    def cmd_status(self, args):
        """Show funds, riders and their orders."""
        print(self.display.render_status())

    def cmd_orders(self, args):
        """Show all orders with timing and assignment details."""
        print(self.display.render_orders())

    def cmd_riders(self, args):
        """Show every rider's status-change log."""
        print(self.display.render_rider_logs())

    def cmd_map(self, args):
        """Show the ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Advance the simulation: ``tick [n]``."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError(f"'{args[0]}' is not an integer") from exc
        if not 1 <= count <= config.MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {config.MAX_TICKS_PER_COMMAND}"
            )
        self.advance(count)
        print(f"Simulated tick is now {globalvar.get_value('tick', 0)}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file: ``save [file]``."""
        path = args[0] if args else self.state_file
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args):
        """List previously entered commands."""
        history = self.inp.history
        if not history:
            print("No commands in history.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Show the command list."""
        print(self.display.render_help())

    def cmd_quit(self, args):
        """Exit the program."""
        self.system.stop()
        print("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator."
    )
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument(
        "--state-file",
        default=DEFAULT_STATE_FILE,
        help="default path used by the 'save' command",
    )
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    if args.config:
        try:
            config.load_config(args.config)
        except (OSError, ValueError) as exc:
            print(f"Could not load configuration ({exc}); using defaults.")

    app = DispatchApp(state_file=args.state_file)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
