"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py`` (optionally ``--config config.json``).
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import CommandError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch.main")

DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICK_BATCH = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Place an order (restaurant then customer, 0-800).
                           Prompts for coordinates when none are given.
  status [st]              Show funds, riders, their states and orders.
  orders [o]               Show details of all orders.
  riders [r]               Show every rider status change event.
  map [m]                  Show the ASCII map with riders and orders.
  tick [n] [t]             Advance the simulation by n ticks (default 1).
  save [file]              Save the system state as JSON.
  history                  Show command history (use !! or !n to re-run).
  help [h, ?]              Show this help.
  quit [q] / exit [x]      Exit the program."""


class Application:
    """Dispatch parsed commands to the system components."""

    def __init__(self, system, order_manager, display, input_manager, out=print):
        """Create the application.

        Args:
            system: SystemManager instance.
            order_manager: OrderManager instance.
            display: DisplayManager instance.
            input_manager: InputManager instance.
            out: Output function.
        """
        self.system = system
        self.om = order_manager
        self.display = display
        self.inp = input_manager
        self.out = out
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
            "exit": self.cmd_quit,
        }

    def execute(self, command, args):
        """Run the handler for ``command``.

        Args:
            command: Canonical command name.
            args: Argument tokens.
        """
        self.handlers[command](args)

    def cmd_start(self, args):
        """Place a new order."""
        coords = self.inp.parse_coordinates(args) if args else self.inp.prompt_coordinates()
        try:
            result = self.om.submit_order(coords)
        except (ValueError, RuntimeError) as exc:
            raise CommandError(str(exc)) from None
        self.out(self.display.order_placed_text(
            result,
            riders=self.system.riders,
            orders=globalvar.get_value("orders", []),
        ))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self.out(self.display.status_text(
            funds=self.system.funds,
            tick=self.system.current_tick,
            riders=self.system.riders,
            pending_count=len(self.system.pending_orders()),
            issues=self.system.check_consistency(),
        ))

    def cmd_orders(self, args):
        """Show all order details."""
        self.out(self.display.orders_text(globalvar.get_value("orders", [])))

    def cmd_riders(self, args):
        """Show the rider event log."""
        self.out(self.display.riders_log_text(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map."""
        self.out("Map:")
        self.out(self.display.render_map(
            riders=self.system.riders,
            orders=globalvar.get_value("orders", []),
        ))
        self.out("R rider  S restaurant  C customer  # street  . empty")

    def cmd_tick(self, args):
        """Advance the simulated clock."""
        count = InputManager.parse_int(args[0], "tick count") if args else 1
        if not 1 <= count <= MAX_TICK_BATCH:
            raise CommandError(f"tick count must be between 1 and {MAX_TICK_BATCH}")
        self.system.run_ticks(count)
        active = sum(1 for r in self.system.riders if not r.is_idle())
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
                 f"Busy riders: {active}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise CommandError(f"could not save state to {path}: {exc}") from None
        self.out(f"System state saved to {path}.")

    def cmd_history(self, args):
        """Show command history."""
        if not self.inp.history:
            self.out("History is empty.")
            return
        for index, line in enumerate(self.inp.history, start=1):
            self.out(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Show help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def build_parser():
    """Create the command-line argument parser.

    Returns:
        Configured argparse.ArgumentParser.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser


def main(argv=None):
    """Run the interactive command loop.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Process exit code.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(args.config)
    app = Application(system, OrderManager(system), DisplayManager(), InputManager())

    print("Food Delivery Order Dispatch System. Type 'help' for commands.")
    while system.is_running():
        try:
            raw = app.inp.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            line = app.inp.expand(raw)
            if not line:
                continue
            command, cmd_args = app.inp.parse(line)
            app.inp.record(line)
            app.execute(command, cmd_args)
        except CommandError as exc:
            print(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except Exception as exc:  # Error recovery: keep the loop alive.
            logger.exception("Unexpected error while executing command")
            print(f"Internal error: {exc}. Attempting state recovery.")
            for action in system.recover_state():
                print(f"  {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
