"""Command-line entry point for the Food Delivery Order Dispatch System.

Run from the project root with::

    python src/main.py [--config path/to/config.json] [--debug]
"""

import argparse
import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order_model import Order
from system import SystemManager

logger = logging.getLogger("dispatch.main")

BANNER = "Food Delivery Order Dispatch Simulator (8x8 grid, 800x800 units)"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (1) Create an order; prompts if coordinates are omitted
  status               (2) Show funds, riders and their orders
  orders               (3) Show all orders with timing and rider data
  riders               (4) Show every rider status change log entry
  map                  (5) Show the ASCII map with riders and orders
  tick [n]             (t) Advance the simulation by n ticks (default 1)
  save [path]              Save state to JSON (default: dispatch_state.json)
  load [path]              Load state from JSON
  history              List previous commands; '!!' repeats the last one
  help                 (h) Show this help
  quit                 (q) Exit (also: exit)
Coordinates must be integers in the range 0-1000."""


class App:
    """Interactive application wiring the managers together."""

    def __init__(self, config_path=None, out=print, reader=None):
        """Create the application.

        Args:
            config_path: Optional JSON configuration file.
            out: Callable used for output (defaults to ``print``).
            reader: Optional callable used to read input lines.
        """
        self.system = SystemManager(config_path=config_path)
        self.display = DisplayManager()
        self.inputs = InputManager(reader=reader)
        self.out = out
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until the system stops running."""
        self.out(BANNER)
        self.out("Type 'help' for commands.")
        while self.system.running:
            try:
                parsed = self.inputs.read_command()
                if parsed is None:
                    continue
                name, args = parsed
                self._handlers[name](args)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("unexpected error while handling command")
                self.out(f"Unexpected error: {exc}. System state preserved.")
        self.out("Goodbye.")

    # ----- command handlers ------------------------------------------------
    def cmd_start(self, args):
        """Create an order, dispatch it and show the assigned route."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            self.out("Enter restaurant and customer coordinates (0-1000).")
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                self.out("Order input cancelled.")
                return
        result = self.system.submit_order(*coords)
        order = result["order"]
        rider = result["rider"]
        lines = [
            f"Order #{order.id} created at tick {order.created_tick}.",
            f"  Restaurant input {order.raw_restaurant} -> grid cell {order.res_pos}",
            f"  Customer   input {order.raw_customer} -> grid cell {order.cus_pos}",
            f"  Delivery distance: {order.distance} units",
            f"  New rider added: {'yes' if result['new_rider'] else 'no'}"
            + (f" (rider #{', #'.join(str(r.rider_id) for r in result['new_riders'])})"
               if result["new_riders"] else ""),
        ]
        if rider is not None:
            lines.append(
                f"  Assigned to rider #{rider.rider_id} "
                f"(state: {rider.state_label}, active orders: {len(rider.active_orders())})")
        else:
            lines.append("  No rider available; the order stays pending until a rider is free.")
        self.out("\n".join(lines))
        if rider is not None:
            self.out(self.display.render_route(rider, order))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self.out(self.display.render_status(
            self.system.funds,
            self.system.riders,
            self.system.tick_count,
            len(self.system.order_manager.pending_orders()),
            self.system.check_consistency(),
        ))

    def cmd_orders(self, args):
        """Show all orders."""
        self.out(self.display.render_orders(self.system.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Show the rider status change log."""
        self.out(self.display.render_rider_history(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map."""
        self.out(self.display.render_map(
            self.system.riders, self.system.order_manager.all_orders()))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            count = InputManager.parse_integer(args[0], "tick count")
        if not 1 <= count <= 10000:
            raise ValueError("tick count must be between 1 and 10000")
        before = self._completed_count()
        self.system.run_ticks(count)
        after = self._completed_count()
        active = sum(1 for o in self.system.order_manager.all_orders()
                     if o.status != Order.COMPLETED)
        self.out(f"Advanced {count} tick(s) -> tick {self.system.tick_count}. "
                 f"Deliveries completed: {after - before}. Active orders: {active}.")

    def cmd_save(self, args):
        """Save the system state to JSON."""
        path = args[0] if args else self.system._config("state_file")
        if self.system.save_state(path):
            self.out(f"State saved to {path}.")
        else:
            self.out(f"Could not save state to {path}.")

    def cmd_load(self, args):
        """Load the system state from JSON."""
        path = args[0] if args else self.system._config("state_file")
        if self.system.load_state(path):
            self.out(f"State loaded from {path}.")
        else:
            self.out(f"Could not load state from {path}; current state kept.")

    def cmd_history(self, args):
        """List previously entered commands."""
        if not self.inputs.history:
            self.out("No command history yet.")
            return
        for index, command in enumerate(self.inputs.history, start=1):
            self.out(f"  {index:>3}  {command}")

    def cmd_help(self, args):
        """Show help text."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the program."""
        self.system.shutdown()

    def _completed_count(self):
        """Return the number of completed orders."""
        return sum(1 for o in self.system.order_manager.all_orders()
                   if o.status == Order.COMPLETED)


def main(argv=None):
    """Parse arguments, configure logging and run the application.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description=BANNER)
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    app = App(config_path=args.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
