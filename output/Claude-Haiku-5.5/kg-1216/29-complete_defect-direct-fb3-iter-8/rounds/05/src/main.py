"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from order_model import COMPLETED
from system import init_system

LOG_FILE = "dispatch.log"
STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Place an order: restaurant then customer
                             coordinates, each 0-800. Prompts if omitted.
  status               (st)  Funds, riders, their state and order list, and map
  orders               (o)   Details of all orders
  riders               (r)   Log of every rider status change
  map                  (m)   ASCII map of riders and active orders
  tick [n]             (t)   Advance the simulation by n ticks (default 1)
  save [path]                Save state as JSON (default dispatch_state.json)
  history                    Show command history
  !!  /  !n                  Repeat the last command / history entry n
  help                 (h)   Show this help
  quit                 (q)   Exit (also: exit)"""

logger = logging.getLogger("dispatch.main")


class DispatchApp:
    """Interactive application loop tying all modules together."""

    def __init__(self, system, inputs=None, display=None, orders=None):
        """Create the application.

        Args:
            system: The :class:`system.SystemManager` instance.
            inputs: Optional :class:`InputManager`.
            display: Optional :class:`DisplayManager`.
            orders: Optional :class:`OrderManager`.
        """
        self.system = system
        self.inputs = inputs or InputManager()
        self.display = display or DisplayManager()
        self.orders = orders or OrderManager()

    def run(self) -> int:
        """Run the main command loop until quit or end of input.

        Returns:
            Process exit code (0 on normal exit).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not raw:
                continue
            try:
                line = self.inputs.expand(raw)
                command, args = InputManager.parse(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
                continue
            if command is None:
                continue
            self.inputs.record(line)
            try:
                self.dispatch(command, args)
            except Exception as exc:  # Error recovery keeps the loop alive.
                logger.exception("Command %r failed", line)
                print(f"Error: {exc}. Repairing system state...")
                for issue in self.system.check_consistency():
                    print(f"  repaired: {issue}")
        print("Goodbye.")
        return 0

    def dispatch(self, command: str, args: list) -> None:
        """Route a parsed command to its handler.

        Args:
            command: Canonical command name.
            args: Remaining tokens from the command line.
        """
        handlers = {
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
        handlers[command](args)

    def _active_orders(self) -> list:
        """Return orders that are not yet completed."""
        return [o for o in self.system.orders if o.status != COMPLETED]

    def cmd_start(self, args: list) -> None:
        """Place an order, dispatch it and simulate it to completion.

        Args:
            args: Optional four coordinate tokens.
        """
        tokens = args
        if not tokens:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        try:
            coords = InputManager.parse_coordinates(tokens)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return
        new_rider = self.system.check_recruitment()
        if not self.system.riders:
            print("No riders available and funds are below the hiring "
                  "threshold; cannot dispatch.")
            return
        order = self.orders.create_order(coords[:2], coords[2:])
        rider = self.orders.assign(order)
        trail = self.orders.execute(self.system, order)
        print(self.display.render_start_summary(
            order, rider, new_rider, len(trail) - 1, trail))

    def cmd_status(self, args: list) -> None:
        """Print funds, riders and the current map.

        Args:
            args: Ignored.
        """
        snapshot = self.system.snapshot()
        print(self.display.render_status(snapshot))
        print(self.display.render_map(self.system.riders,
                                      self._active_orders()))

    def cmd_orders(self, args: list) -> None:
        """Print details for all orders.

        Args:
            args: Ignored.
        """
        print(self.display.render_orders(self.system.orders))

    def cmd_riders(self, args: list) -> None:
        """Print the status change log for all riders.

        Args:
            args: Ignored.
        """
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: list) -> None:
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        print(self.display.render_map(self.system.riders,
                                      self._active_orders()))

    def cmd_tick(self, args: list) -> None:
        """Advance the simulation clock.

        Args:
            args: Optional tick count between 1 and 1000.

        Raises:
            ValueError: If the count is invalid (reported to the user).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                print(f"Input error: '{args[0]}' is not an integer")
                return
            if not 1 <= count <= 1000:
                print("Input error: tick count must be between 1 and 1000")
                return
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.system.tick_count}")

    def cmd_save(self, args: list) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else STATE_FILE
        self.system.save_state(path)
        print(f"State saved to {path}")

    def cmd_history(self, args: list) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        print(self.inputs.history_text())

    def cmd_help(self, args: list) -> None:
        """Print the command help text.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: list) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.system.stop()


def main(argv=None) -> int:
    """Configure logging, load settings, initialise the system and run.

    Args:
        argv: Optional list of command-line arguments; the first entry may be
            a path to a JSON configuration file.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        filename=LOG_FILE,
        filemode="a",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = list(sys.argv[1:] if argv is None else argv)
    config.load_settings(args[0] if args else config.DEFAULT_CONFIG_PATH)
    system = init_system()
    logger.info("Simulator started")
    app = DispatchApp(system)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
