"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from order_model import ORDER_PENDING  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

LOG_PATH = "dispatch.log"
CONFIG_PATH = "dispatch_config.json"
SNAPSHOT_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (prompts if no coordinates given)
  status              [st] Show funds, riders, and their orders
  orders              [o]  Show all orders with timing and rider data
  riders              [r]  Show the status-change log of all riders
  map                 [m]  Show the ASCII map with riders and orders
  tick [n]            [t]  Advance simulated time by n ticks (default 1)
  save [path]         [w]  Save a JSON snapshot of the system state
  history             [h]  Show command history
  help                [?]  Show this help
  quit / exit         [q]  Leave the program
Coordinates are integers in 0-800."""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self) -> None:
        """Initialise global state, load configuration, and wire commands."""
        self.system: SystemManager = init_system()
        self.system.load_config(CONFIG_PATH)
        self.display = DisplayManager()
        self.inp = InputManager()
        self.order_manager = OrderManager()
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
            "exit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the user quits or input ends."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                self.execute(line)
            except (EOFError, KeyboardInterrupt):
                print()
                break
        print("Goodbye.")

    def execute(self, line: str) -> None:
        """Parse and run one command line, recovering from errors.

        Args:
            line: Raw command line.
        """
        try:
            name, args = self.inp.parse_command(line)
            self.commands[name](args)
        except InputError as exc:
            print(f"Input error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # noqa: BLE001 - keep the simulator alive
            logger.exception("command failed: %s", line)
            print(f"Unexpected error: {exc}. Running consistency recovery...")
            for fix in self.system.check_and_repair():
                print(f"  repaired: {fix}")

    def _pending_count(self) -> int:
        """Return the number of orders still waiting for a rider."""
        return sum(1 for o in self.system.orders if o.status == ORDER_PENDING)

    def cmd_start(self, args: list) -> None:
        """Create an order, dispatch it, and show the assigned route.

        Args:
            args: Optional four coordinate tokens.
        """
        coords = self.inp.parse_coordinates(args) if args else self.inp.prompt_coordinates()
        order = self.order_manager.create_order(coords)
        self.order_manager.submit(order)
        riders_before = len(self.system.riders)
        self.system.dispatch()
        new_rider = len(self.system.riders) > riders_before

        rx, ry, cx, cy = coords
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant: input ({rx},{ry}) -> grid cell "
              f"(col {rx // 100 if rx < 800 else 7}, row {ry // 100 if ry < 800 else 7}), "
              f"center {order.res_pos}")
        print(f"  Customer:   input ({cx},{cy}) -> grid cell "
              f"(col {cx // 100 if cx < 800 else 7}, row {cy // 100 if cy < 800 else 7}), "
              f"center {order.cus_pos}")
        print(f"  New rider added: {'yes' if new_rider else 'no'}")

        if order.status == ORDER_PENDING:
            print("  No rider is available (capacity reached or insufficient funds). "
                  "The order stays pending.")
            return

        rider = self.system.get_rider(order.rider_id)
        if rider is None:
            print("  Assignment inconsistent; running recovery.")
            self.system.check_and_repair()
            return
        print(f"  Assigned to rider {rider.rider_id} (speed {rider.speed} units/tick).")
        print(self.display.render_route(order, rider))

    def cmd_status(self, args: list) -> None:
        """Show system status including funds and all riders.

        Args:
            args: Unused.
        """
        print(self.display.render_status(
            self.system.funds, self.system.current_tick,
            self.system.riders, self._pending_count()))

    def cmd_orders(self, args: list) -> None:
        """Show details of all orders.

        Args:
            args: Unused.
        """
        print(self.display.render_orders(self.system.orders))

    def cmd_riders(self, args: list) -> None:
        """Show the status-change history of all riders.

        Args:
            args: Unused.
        """
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: list) -> None:
        """Show the ASCII map with riders and active orders.

        Args:
            args: Unused.
        """
        print(self.display.render_map(self.system.riders, self.system.orders))

    def cmd_tick(self, args: list) -> None:
        """Advance simulated time.

        Args:
            args: Optional number of ticks.

        Raises:
            InputError: If the count is not a positive integer within limits.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
            if not 1 <= count <= MAX_TICKS_PER_COMMAND:
                raise InputError(f"tick count must be 1-{MAX_TICKS_PER_COMMAND}")
        self.system.advance(count)
        print(f"Advanced {count} tick(s). Now at tick {self.system.current_tick}. "
              f"Funds: {self.system.funds}.")

    def cmd_save(self, args: list) -> None:
        """Save a JSON snapshot of the system state.

        Args:
            args: Optional output path.
        """
        path = args[0] if args else SNAPSHOT_PATH
        try:
            self.system.save_snapshot(path)
        except OSError as exc:
            print(f"Could not save snapshot: {exc}")
            return
        print(f"Snapshot saved to {path}.")

    def cmd_history(self, args: list) -> None:
        """Print the command history.

        Args:
            args: Unused.
        """
        if not self.inp.history:
            print("No commands in history.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: list) -> None:
        """Print the command help.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: list) -> None:
        """Stop the main loop.

        Args:
            args: Unused.
        """
        self.system.stop()


def main() -> int:
    """Configure logging, create the application, and run it.

    Returns:
        Process exit code.
    """
    try:
        logging.basicConfig(
            filename=LOG_PATH,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    try:
        import readline  # noqa: F401 - enables arrow-key command history
    except ImportError:
        pass
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
