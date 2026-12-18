"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config FILE] [--load FILE] [--debug]
"""

import argparse
import logging
import sys

import globalvar
import system
from display import DisplayManager
from input_manager import CommandError, InputManager
from order import OrderManager

logger = logging.getLogger("dispatch.main")

WELCOME = ("Food Delivery Dispatch Simulator. Every command advances the "
           "simulation by one tick. Type 'help' for commands.")

HELP_TEXT = """Commands (shortcut in brackets):
  start   [n]  Create an order: restaurant_x restaurant_y customer_x customer_y (0-800)
  status  [s]  Show system funds, riders, positions and order lists
  orders  [o]  Show all orders with time, distance, efficiency and rider
  riders  [r]  Show every recorded rider status change
  map     [m]  Show the ASCII street map with riders and active orders
  tick    [t]  Advance time by N ticks (default 1), e.g. 'tick 10'
  history [h]  Show recent commands   (note: 'h' is help; use 'history')
  save [file]  Save state to JSON (default dispatch_state.json)
  load [file]  Load state from a JSON file
  help    [?]  Show this help
  quit    [q]  Exit the program (exit [e] also works)
Empty line: advance one tick without any action.
"""


class DispatchApp:
    """Interactive command loop that ties together all modules."""

    def __init__(self, manager, inputs=None, output=print):
        """Create the application.

        Args:
            manager: SystemManager instance.
            inputs: Optional InputManager (created when omitted).
            output: Callable used to print messages.
        """
        self.manager = manager
        self.out = output
        self.inputs = inputs or InputManager(output=output)
        self.display = DisplayManager()
        self.orders = OrderManager()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "load": self.cmd_load,
        }

    def _prompt(self):
        """Build the command prompt including the current tick."""
        return f"[t={self.manager.tick_count}] > "

    def run(self):
        """Run the main loop: one iteration per command or tick."""
        self.out(WELCOME)
        while self.manager.running:
            try:
                line = self.inputs.read_line(self._prompt())
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            try:
                command, args = self.inputs.parse(line)
            except CommandError as exc:
                self.out(f"Error: {exc}")
                continue
            if command in ("quit", "exit"):
                self.manager.stop()
                break
            if command == "help":
                self.out(HELP_TEXT)
                continue
            try:
                if command:
                    self._handlers[command](args)
            except (CommandError, ValueError, RuntimeError, OSError) as exc:
                self.out(f"Error: {exc}")
                continue
            except Exception:  # noqa: BLE001 - keep the simulator running
                logger.exception("unexpected error while handling '%s'", command)
                self.out("Internal error: command aborted, state preserved. See log.")
                continue
            try:
                self.manager.tick()
            except Exception:  # noqa: BLE001
                logger.exception("tick failed")
        self.out("Goodbye.")

    def cmd_start(self, args):
        """Handle 'start': create an order and show the assignment result."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.read_coordinates(
                "Enter restaurant_x restaurant_y customer_x customer_y (0-800), 'c' to cancel: ")
            if coords is None:
                self.out("Order input cancelled.")
                return
        result = self.orders.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        rider = next(r for r in self.manager.riders if r.rider_id == result["rider_id"])
        self.out(
            f"Order #{result['order_id']} accepted.\n"
            f"  Restaurant grid position: {result['restaurant']}\n"
            f"  Customer grid position:   {result['customer']}\n"
            f"  Assigned rider: {result['rider_id']} "
            f"(new rider recruited: {'yes' if result['new_rider'] else 'no'})\n"
            f"  Rider speed: {result['rider_speed']} units/tick, "
            f"route length: {len(result['route'])} units, "
            f"estimated time: {result['eta_ticks']} ticks\n"
            f"  System funds: {result['funds']}")
        self.out("Route map (*):")
        self.out(self.display.render_map([rider], self.orders.active_orders(), result["route"]))

    def cmd_status(self, _args):
        """Handle 'status': funds, riders and consistency check."""
        self.out(self.display.render_status(self.manager.funds, self.manager.riders))
        issues = self.manager.check_consistency(repair=True)
        if issues:
            self.out("Consistency issues (repaired where possible):")
            for issue in issues:
                self.out(f"  - {issue}")
        else:
            self.out("Consistency check: OK")

    def cmd_orders(self, _args):
        """Handle 'orders': table of all orders."""
        self.out(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, _args):
        """Handle 'riders': full status change history."""
        self.out(self.display.render_rider_history(self.manager.riders))

    def cmd_map(self, _args):
        """Handle 'map': ASCII map of riders and active orders."""
        self.out(self.display.render_map(self.manager.riders, self.orders.active_orders()))

    def cmd_tick(self, args):
        """Handle 'tick [N]': advance N ticks (one more is added by the loop)."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise CommandError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise CommandError("tick count must be between 1 and 1000")
        for _ in range(count - 1):
            self.manager.tick()
        self.out(f"Advanced {count} tick(s); current tick is {self.manager.tick_count + 1}.")

    def cmd_history(self, _args):
        """Handle 'history': list the most recent commands."""
        recent = self.inputs.history[-20:]
        if not recent:
            self.out("No command history yet.")
            return
        for index, line in enumerate(recent, start=1):
            self.out(f"  {index:>2}. {line}")

    def cmd_save(self, args):
        """Handle 'save [file]': persist the state to JSON."""
        path = args[0] if args else "dispatch_state.json"
        self.manager.save_state(path)
        self.out(f"State saved to {path}.")

    def cmd_load(self, args):
        """Handle 'load [file]': restore the state from JSON."""
        if not args:
            raise CommandError("usage: load FILE")
        self.manager.load_state(args[0])
        self.out(f"State loaded from {args[0]}.")


def configure_logging(debug=False, log_file=None):
    """Configure logging to stderr (and optionally a file)."""
    handlers = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--load", help="JSON state file to restore at startup")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--log-file", help="also write logs to this file")
    args = parser.parse_args(argv)
    configure_logging(args.debug, args.log_file)

    try:
        manager = system.init_system(args.config)
    except (OSError, ValueError) as exc:
        print(f"Warning: could not load configuration ({exc}); using defaults.")
        manager = system.init_system()
    if args.load:
        try:
            manager.load_state(args.load)
            print(f"State loaded from {args.load}.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Warning: could not load state ({exc}); starting fresh.")
            manager = system.init_system(args.config) if args.config else system.init_system()

    app = DispatchApp(manager)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
