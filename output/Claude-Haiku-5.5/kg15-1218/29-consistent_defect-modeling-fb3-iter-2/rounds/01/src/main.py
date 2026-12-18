"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py``. Every loop iteration reads one command,
executes it and advances the simulation by one tick.
"""

import logging
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import globalvar  # noqa: E402
from display import HELP_TEXT, DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import PROJECT_ROOT, init_system  # noqa: E402

LOGGER = logging.getLogger("dispatch")


class Application:
    """Interactive command loop tying input, system and display together."""

    def __init__(self, input_manager=None, display=None, output=print) -> None:
        """Create the application.

        Args:
            input_manager: Optional InputManager (for testing or customization).
            display: Optional DisplayManager.
            output: Function used to print messages.
        """
        self.inp = input_manager or InputManager(output_func=output)
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self.out = output
        self.system = None
        self.commands = {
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
        """Run the main loop until the user quits or input ends."""
        self.system = init_system()
        self.out("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        self.out("Type 'help' for commands.")
        while globalvar.get_value("is_running"):
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                globalvar.set_value("is_running", False)
                break
            try:
                self.handle_line(line)
            except ValueError as exc:
                self.out(f"Input error: {exc}")
            except Exception as exc:  # keep running after unexpected errors
                LOGGER.exception("Command failed: %r", line)
                self.out(f"Unexpected error: {exc}. System state preserved.")
            if globalvar.get_value("is_running"):
                try:
                    self.system.tick()
                except Exception:
                    LOGGER.exception("Tick failed")
                    self.out("Internal error during tick; continuing.")
        self._auto_save()
        self.out("Goodbye.")

    def _auto_save(self) -> None:
        """Persist the system state on exit, ignoring I/O failures."""
        if self.system is None:
            return
        try:
            self.system.save_state()
        except OSError as exc:
            LOGGER.warning("Auto-save failed: %s", exc)

    def handle_line(self, line: str) -> None:
        """Parse and dispatch one command line."""
        if not line.strip():
            return
        command, args = self.inp.parse_command(line)
        if command is None:
            self.out(f"Unknown command '{line.split()[0]}'. Type 'help'.")
            return
        self.commands[command](args)

    def cmd_start(self, args) -> None:
        """Accept a new order and show the assignment and route map."""
        rx, ry, cx, cy = self.inp.request_order_coordinates(args)
        order, new_rider, rider = self.system.submit_order((rx, ry), (cx, cy))
        if rider is None:
            self.out(f"Order #{order.id} is pending: no rider is available "
                     f"(funds {self.system.funds}, need 300 to recruit).")
            return
        route = self.planner.trace_route(
            rider.location,
            [(order.restaurant_x, order.restaurant_y),
             (order.customer_x, order.customer_y)],
        )
        self.out(self.display.format_start_result(order, new_rider, rider, route))
        self.out(self.display.render_map(self.system.riders,
                                         self.system.order_manager.orders,
                                         route))

    def cmd_status(self, args) -> None:
        """Show funds, riders and their order lists."""
        self.out(self.display.format_status(self.system))

    def cmd_orders(self, args) -> None:
        """Show details for every order."""
        self.out(self.display.format_orders(self.system.order_manager.orders))

    def cmd_riders(self, args) -> None:
        """Show the status-change log of every rider."""
        self.out(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args) -> None:
        """Show the ASCII map with riders and order points."""
        self.out(self.display.render_map(self.system.riders,
                                         self.system.order_manager.orders))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by the requested number of ticks."""
        count = self.inp.parse_tick_count(args)
        self.system.run_ticks(count)
        self.out(f"Advanced {count} tick(s). Simulated time: "
                 f"{self.system.current_time}")

    def cmd_save(self, args) -> None:
        """Save the system state to the default JSON file."""
        path = self.system.save_state()
        self.out(f"State saved to {path}")

    def cmd_history(self, args) -> None:
        """Print the command history."""
        history = self.inp.command_history
        if not history:
            self.out("No commands yet.")
            return
        for index, entry in enumerate(history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        globalvar.set_value("is_running", False)


def configure_logging() -> None:
    """Send diagnostic logs to dispatch.log in the project root."""
    logging.basicConfig(
        filename=os.path.join(PROJECT_ROOT, "dispatch.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    configure_logging()
    app = Application()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
