"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python main.py`` from the ``src`` directory, or
``python src/main.py`` from the project root.

Each iteration of the main loop reads one command. The ``tick`` command
advances the simulated clock by one or more units of time (ticks), during
which riders move and deliveries progress.
"""

import logging
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

PROMPT = "dispatch> "

HELP_TEXT = """Commands (aliases in brackets):
  start [rx ry cx cy] [s]  Create an order: restaurant x y, customer x y (0-800).
                           Prompts for the values when none are given.
  status [st]              Show funds, riders, their states and orders.
  orders [o]               Show details for all orders.
  riders [r]               Show the status-change log of every rider.
  map [m]                  Show the ASCII map (riders, restaurants, customers).
  tick [n] [t]             Advance the simulated clock by n ticks (default 1).
  save [w]                 Save configuration, riders and orders to JSON.
  history [hist]           Show the command history.
  help [h, ?]              Show this help text.
  quit [q] / exit [x]      Save and exit the program.
Shortcuts: an empty line or '!!' repeats the last command."""


class DispatchApp:
    """Interactive command loop tying all modules together.

    Attributes:
        system: The SystemManager instance.
        order_manager: OrderManager used for order handling.
        display: DisplayManager for text output.
        input_manager: InputManager for parsing commands.
    """

    def __init__(self, system):
        """Create the application around an initialized system.

        Args:
            system: SystemManager returned by ``init_system``.
        """
        self.system = system
        self.order_manager = system.order_manager
        self.display = DisplayManager(system)
        self.input_manager = InputManager()
        self._handlers = {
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
        """Run the main loop until the program is told to stop."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while globalvar.get_value("running", True):
            try:
                line = input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                print()
                self.cmd_quit([])
                break
            self.process_line(line)

    def process_line(self, line):
        """Execute one input line, reporting errors without stopping.

        Args:
            line: Raw input line.
        """
        try:
            parsed = self.input_manager.parse(line)
            if parsed is None:
                return
            command, args = parsed
            self._handlers[command](args)
        except ValueError as exc:
            print(f"Error: {exc}")
        except EOFError:
            raise
        except Exception:
            logger.exception("Unexpected error while running a command")
            print("Unexpected internal error. The system state has been checked and repaired.")
            self.system.repair()

    def cmd_start(self, args):
        """Create an order, assign it to a rider, and show the route.

        Args:
            args: Optional four coordinate tokens.
        """
        if args:
            values = args
        else:
            values = input("Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        coords = InputManager.parse_coordinates(values)
        order = self.order_manager.create_order(coords[:2], coords[2:])
        new_riders = self.system.check_recruitment()
        rider = self.order_manager.assign(order)
        if rider is None:
            print(f"Order #{order.id} queued: no rider is available yet "
                  f"(funds {self.system.funds}, recruitment threshold "
                  f"{self.system.config['recruit_threshold']}). Use 'tick' to advance time.")
            return
        points = [rider.position] + PathPlanner.plan_route(
            rider.position, [order.res_pos, order.cus_pos])
        length = PathPlanner.path_length(points)
        ticks = math.ceil(length / rider.speed) if length else 0
        print(self.display.format_assignment(order, rider, new_riders, points, length, ticks))

    def cmd_status(self, args):
        """Show the simulation status snapshot.

        Args:
            args: Unused.
        """
        print(self.display.format_status())

    def cmd_orders(self, args):
        """Show details for all orders.

        Args:
            args: Unused.
        """
        print(self.display.format_orders())

    def cmd_riders(self, args):
        """Show the status-change log of all riders.

        Args:
            args: Unused.
        """
        print(self.display.format_rider_logs())

    def cmd_map(self, args):
        """Show the ASCII map.

        Args:
            args: Unused.
        """
        print(self.display.render_map())

    def cmd_tick(self, args):
        """Advance the simulated clock.

        Args:
            args: Optional tick count.
        """
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            for order in self.system.tick():
                print(f"tick {self.system.tick_count}: order #{order.id} delivered "
                      f"by rider #{order.rider_id} (time taken {order.time_taken})")
        print(f"Now at tick {self.system.tick_count}. Funds: {self.system.funds}. "
              f"Riders: {len(self.system.riders)}.")

    def cmd_save(self, args):
        """Save the system state to the JSON state file.

        Args:
            args: Unused.
        """
        path = self.system.save_state()
        print(f"State saved to {path}")

    def cmd_history(self, args):
        """Show the command history.

        Args:
            args: Unused.
        """
        entries = self.input_manager.history
        if not entries:
            print("No commands in history.")
            return
        for index, entry in enumerate(entries, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args):
        """Show the help text.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args):
        """Save the state and stop the main loop.

        Args:
            args: Unused.
        """
        globalvar.set_value("running", False)
        try:
            self.system.save_state()
        except OSError as exc:
            print(f"Warning: could not save state: {exc}")
        print("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (unused, reserved for future options).

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        import readline  # noqa: F401  (enables arrow-key history where available)
    except ImportError:
        pass
    system = init_system()
    app = DispatchApp(system)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
