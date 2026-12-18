"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py [--config config.json] [--debug]``
"""

import argparse
import logging
import math
import sys

import config as cfg
from display import DisplayManager
from input_manager import InputError, InputManager
from order import NoRiderAvailableError
from path_planner import PathNotFoundError, PathPlanner, manhattan
from rider import STATE_NAMES
from system import init_system

LOGGER = logging.getLogger("fooddispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for coordinates if none are given.
  status (st)          Show system funds, riders and their orders.
  orders (o)           Show details for all orders.
  riders (r)           Show the status-change records of every rider.
  map (m)              Show the ASCII map with riders and active orders.
  tick (t) [n]         Advance the simulation by n ticks (default 1).
  save [path]          Save a JSON snapshot (default snapshot.json).
  history              Show recent commands.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q, exit)       Exit the program."""


def _path_length(points):
    """Return the total Manhattan length of a point sequence.

    Args:
        points (list[tuple[int, int]]): Ordered points.

    Returns:
        int: Total distance.
    """
    return sum(manhattan(a, b) for a, b in zip(points, points[1:]))


class DispatchApp:
    """Interactive application that maps commands to system actions."""

    def __init__(self, system, inputs, display):
        """Create the application.

        Args:
            system (SystemManager): Core system manager.
            inputs (InputManager): Command reader and validator.
            display (DisplayManager): Output renderer.
        """
        self.system = system
        self.inputs = inputs
        self.display = display
        self.planner = PathPlanner()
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
        }

    def run(self):
        """Run the interactive loop until quit, EOF or interrupt."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                parsed = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                self.system.stop()
                break
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            if parsed is None:
                continue
            command, args = parsed
            try:
                self._handlers[command](args)
            except InputError as exc:
                print(f"Input error: {exc}")
            except (NoRiderAvailableError, PathNotFoundError) as exc:
                print(f"Dispatch error: {exc}")
            except Exception:  # Error recovery: keep the session alive.
                LOGGER.exception("Unexpected error while running '%s'",
                                 command)
                print("An internal error occurred; the system state was "
                      "preserved. See the log for details.")

    def cmd_start(self, args):
        """Create an order, dispatch it and show the assigned route.

        Args:
            args (list[str]): Optional four coordinates.
        """
        coords = (self.inputs.parse_coordinates(args) if args
                  else self.inputs.prompt_coordinates())
        if coords is None:
            print("Order cancelled.")
            return
        manager = self.system.order_manager
        order = manager.create_order(coords[:2], coords[2:])
        riders_before = len(self.system.riders)
        try:
            rider = self.system.dispatch_order(order)
        except Exception:
            order.cancel()
            raise
        added = len(self.system.riders) > riders_before

        route = [rider.position]
        route += self.planner.plan(rider.position, order.res_pos)
        route += self.planner.plan(order.res_pos, order.cus_pos)
        eta = math.ceil(_path_length(route) / rider.speed)

        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant grid centre : {order.res_pos} "
              f"(entered {order.res_raw})")
        print(f"  Customer grid centre   : {order.cus_pos} "
              f"(entered {order.cus_raw})")
        if added:
            print(f"  New rider recruited    : yes (rider #{rider.rider_id}, "
                  f"cost {cfg.RIDER_RECRUIT_COST})")
        else:
            print("  New rider recruited    : no")
        print(f"  Assigned rider         : #{rider.rider_id} at "
              f"{rider.position}, {STATE_NAMES[rider.state]}, "
              f"speed {rider.speed} units/tick")
        print(f"  Estimated time         : {eta} ticks for this order "
              f"(excludes queued orders)")
        print("Route map:")
        print(self.display.render_map(
            self.system.riders, manager.active_orders(), route=route))

    def cmd_status(self, _args):
        """Show the system status snapshot.

        Args:
            _args (list[str]): Unused.
        """
        print(self.display.render_status(
            self.system.funds, self.system.tick_count, self.system.riders))

    def cmd_orders(self, _args):
        """Show details for all orders.

        Args:
            _args (list[str]): Unused.
        """
        print(self.display.render_orders(self.system.order_manager.all_orders()))

    def cmd_riders(self, _args):
        """Show the status-change records of every rider.

        Args:
            _args (list[str]): Unused.
        """
        print(self.display.render_riders(self.system.riders))

    def cmd_map(self, _args):
        """Show the ASCII map with riders and active orders.

        Args:
            _args (list[str]): Unused.
        """
        print(self.display.render_map(
            self.system.riders, self.system.order_manager.active_orders()))

    def cmd_tick(self, args):
        """Advance the simulation and report consistency problems.

        Args:
            args (list[str]): Optional tick count.
        """
        count = self.inputs.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        problems = self.system.check_consistency()
        print(f"Simulated tick is now {self.system.tick_count}.")
        for problem in problems:
            print(f"Consistency warning: {problem}")
            LOGGER.warning("Consistency warning: %s", problem)

    def cmd_save(self, args):
        """Write a JSON snapshot of the system state.

        Args:
            args (list[str]): Optional output path.
        """
        path = args[0] if args else cfg.DEFAULT_SNAPSHOT_PATH
        try:
            self.system.save_snapshot(path)
        except OSError as exc:
            print(f"Could not save snapshot: {exc}")
            return
        print(f"Snapshot saved to {path}.")

    def cmd_history(self, _args):
        """Show the most recent commands.

        Args:
            _args (list[str]): Unused.
        """
        recent = self.inputs.history[-20:]
        if not recent:
            print("No commands entered yet.")
        for index, line in enumerate(recent, start=1):
            print(f"  {index:>2}. {line}")

    def cmd_help(self, _args):
        """Print the command list.

        Args:
            _args (list[str]): Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop.

        Args:
            _args (list[str]): Unused.
        """
        self.system.stop()
        print("Goodbye.")


def parse_arguments(argv):
    """Parse command-line arguments.

    Args:
        argv (list[str] | None): Argument list.

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=cfg.DEFAULT_CONFIG_PATH,
                        help="JSON configuration file path")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Program entry point.

    Args:
        argv (list[str] | None): Command-line arguments.

    Returns:
        int: Process exit code.
    """
    options = parse_arguments(argv)
    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    cfg.load_config(options.config)
    system = init_system()
    app = DispatchApp(system, InputManager(), DisplayManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
