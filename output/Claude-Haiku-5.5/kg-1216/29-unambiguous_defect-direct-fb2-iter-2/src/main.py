"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py [--debug]

Each accepted command line is one interaction step; simulated time advances
one tick per tick unit requested with the 'tick' command, and riders move
only during ticks.
"""

import logging
import os
import sys

import config
import system
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import NoRiderAvailableError, OrderManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = ("Food Delivery Order Dispatch System (8x8 grid, 800x800 units)\n"
          "Type 'help' for commands.")
MAX_TICK_BATCH = 1000


class DispatchApp:
    """Ties together the managers and implements each user command."""

    def __init__(self, input_manager=None, output=print):
        """Create the application.

        Args:
            input_manager: Optional InputManager (defaults to a new one).
            output: Callable used for all output.
        """
        self.sm = SystemManager()
        self.om = OrderManager(self.sm)
        self.dm = DisplayManager()
        self.planner = PathPlanner()
        self.im = input_manager or InputManager()
        self.out = output

    def run(self):
        """Run the main command loop until quit or end of input.

        Returns:
            Process exit code (0).
        """
        self.out(BANNER)
        while self.sm.is_running():
            try:
                line = self.im.read_command()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            if not line:
                continue
            command, args = InputManager.parse_command(line)
            if not command:
                continue
            try:
                self.handle(command, args)
            except Exception:  # keep the simulation alive on unexpected errors
                logger.exception("Error while handling command %r", line)
                self.out("An unexpected error occurred; state was preserved. "
                         "Details were written to the log.")
        self.out("Goodbye.")
        return 0

    def handle(self, command, args):
        """Dispatch a parsed command to its handler."""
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
            "exit": self.cmd_quit,
        }
        handler = handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{command}'. Type 'help' for a list.")
            return
        handler(args)

    def cmd_start(self, args):
        """Submit an order and show the assignment and planned route."""
        if args:
            try:
                coords = InputManager.parse_coordinates(args)
            except ValueError as exc:
                self.out(f"Invalid input: {exc}")
                return
        else:
            coords = self.im.prompt_coordinates()
            if coords is None:
                self.out("Order entry cancelled.")
                return
        try:
            result = self.om.submit_order(coords)
        except (ValueError, NoRiderAvailableError) as exc:
            self.out(f"Order rejected: {exc}")
            return

        order = result["order"]
        rider = result["rider"]
        targets = rider.pending_targets()
        eta = self.planner.estimate_ticks((rider.x, rider.y), targets,
                                          rider.speed)
        route = self.planner.route_points((rider.x, rider.y), targets)
        self.out(f"Order #{order.id} accepted.")
        self.out(f"Restaurant grid position: {order.res_pos}")
        self.out(f"Customer grid position:   {order.cus_pos}")
        self.out(f"New rider added: {'yes' if result['new_rider'] else 'no'}")
        self.out(f"Assigned rider: #{rider.rider_id} | speed: {rider.speed} "
                 f"units/tick | estimated time: {eta} ticks")
        self.out(self.dm.render_map(riders=[rider],
                                    orders=self.om.active_orders(),
                                    route=route))

    def cmd_status(self, args):
        """Show the system status snapshot."""
        self.out(self.dm.format_status(self.sm.get_funds(),
                                       self.sm.current_tick(),
                                       self.sm.riders(),
                                       config.MAX_RIDERS))
        issues = self.sm.check_consistency()
        if issues:
            self.out("Consistency warnings:")
            for issue in issues:
                self.out(f"  - {issue}")

    def cmd_orders(self, args):
        """Show the table of all orders."""
        self.out(self.dm.format_orders(self.om.all_orders()))

    def cmd_riders(self, args):
        """Show the status-change log of every rider."""
        self.out(self.dm.format_rider_logs(self.sm.riders()))

    def cmd_map(self, args):
        """Show the current map with riders and active orders."""
        self.out(self.dm.render_map(riders=self.sm.riders(),
                                    orders=self.om.active_orders()))

    def cmd_tick(self, args):
        """Advance simulated time, printing key events as they occur."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.out(f"'{args[0]}' is not an integer tick count.")
                return
            if not 1 <= count <= MAX_TICK_BATCH:
                self.out(f"Tick count must be between 1 and {MAX_TICK_BATCH}.")
                return
        for _ in range(count):
            events = self.sm.advance_tick()
            for entry in events:
                order_text = (f" order #{entry['order_id']}"
                              if entry["order_id"] is not None else "")
                self.out(f"tick {entry['tick']}: rider #{entry['rider_id']} "
                         f"{entry['event']}{order_text} at "
                         f"({entry['x']},{entry['y']})")
        self.out(f"Simulated time is now tick {self.sm.current_tick()}.")

    def cmd_save(self, args):
        """Write a JSON snapshot of the system state."""
        path = args[0] if args else config.DEFAULT_SNAPSHOT_PATH
        try:
            self.sm.save_snapshot(path)
        except OSError as exc:
            self.out(f"Could not save snapshot: {exc}")
            return
        self.out(f"Snapshot saved to {path}.")

    def cmd_history(self, args):
        """Print previously entered commands."""
        entries = self.im.history()
        if not entries:
            self.out("No commands entered yet.")
            return
        for index, entry in enumerate(entries, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Print the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.sm.stop()


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (excluding program name).

    Returns:
        Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in argv else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if os.path.exists(config.DEFAULT_CONFIG_PATH):
        config.load_json_config(config.DEFAULT_CONFIG_PATH)
    system.init_system()
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
