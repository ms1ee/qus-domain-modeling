"""Entry point for the food delivery dispatch simulator (command line)."""

import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from system import STATE_PATH, SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Map: 8x8 grid, 800x800 units."
)
TICK_LIMIT = 1000


def configure_logging(path="dispatch.log"):
    """Send diagnostic logs to a file so the console stays clean.

    Args:
        path: Log file path.
    """
    try:
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class DispatchApp:
    """Interactive command loop tying the managers together."""

    def __init__(self):
        """Create the system, display and input managers."""
        self.system = SystemManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.handlers = {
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
        }

    def run(self):
        """Run the main command loop until the user quits."""
        print(WELCOME)
        for rider in self.system.check_recruitment():
            print(f"Rider #{rider.rider_id} recruited (funds {self.system.funds}).")
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args = self.inputs.parse_command(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not command:
                continue
            try:
                self.handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except (ValueError, KeyError, RuntimeError) as exc:
                print(f"Error: {exc}")
                logger.warning("Command '%s' failed: %s", command, exc)
            except Exception as exc:  # keep the loop alive on unexpected errors
                print("Unexpected error; system state has been preserved.")
                logger.exception("Unexpected failure in '%s': %s", command, exc)
        self.system.save_state(STATE_PATH)
        print("Goodbye.")

    def _cmd_start(self, args):
        """Create an order, assign a rider and show the route."""
        if not args:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            args = InputManager.split_tokens(self.inputs.read_line(prompt))
        coords = InputManager.parse_coordinates(args)
        result = self.system.start_order(coords)
        order = result["order"]
        map_text = self.display.render_map(
            riders=[result["rider"]],
            restaurants=[order.res_pos],
            customers=[order.cus_pos],
            route=order.route,
        )
        print(self.display.format_order_result(result, map_text))

    def _cmd_status(self, _args):
        """Print funds and every rider's state."""
        print(self.display.format_status(
            self.system.funds, self.system.tick_count, self.system.riders))

    def _cmd_orders(self, _args):
        """Print details for every order."""
        print(self.display.format_orders(self.system.order_manager.all_orders()))

    def _cmd_riders(self, _args):
        """Print the status-change log for every rider."""
        print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, _args):
        """Print the map with riders and active orders."""
        active = self.system.order_manager.active_orders()
        print(self.display.render_map(
            riders=self.system.riders,
            restaurants=[o.res_pos for o in active],
            customers=[o.cus_pos for o in active],
        ))

    def _cmd_tick(self, args):
        """Advance simulated time by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer.") from None
            if not 1 <= count <= TICK_LIMIT:
                raise InputError(f"Tick count must be between 1 and {TICK_LIMIT}.")
        for _ in range(count):
            for order in self.system.tick():
                print(f"Tick {self.system.tick_count}: order #{order.id} delivered.")
        print(f"Time is now tick {self.system.tick_count}; funds {self.system.funds}.")

    def _cmd_history(self, _args):
        """List recently entered commands."""
        if not self.inputs.history:
            print("No command history.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>3}  {entry}")

    def _cmd_save(self, _args):
        """Persist the current state to disk."""
        if self.system.save_state(STATE_PATH):
            print(f"State saved to {STATE_PATH}.")
        else:
            print("Could not save state; see dispatch.log.")

    def _cmd_help(self, _args):
        """Print the command list."""
        print(self.display.format_help())

    def _cmd_quit(self, _args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (unused; reserved for future flags).

    Returns:
        Process exit code.
    """
    configure_logging()
    init_system()
    try:
        app = DispatchApp()
        app.run()
    except Exception as exc:  # last-resort recovery
        logger.exception("Fatal error: %s", exc)
        print(f"Fatal error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
