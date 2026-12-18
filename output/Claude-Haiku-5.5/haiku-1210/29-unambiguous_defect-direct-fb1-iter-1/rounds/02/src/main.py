"""Command-line entry point for the food delivery dispatch simulator.

Every command processed by the loop counts as one simulated tick (the
``quit``, ``help`` and ``history`` commands excepted). The ``step N``
command advances the simulation by N ticks.
"""

import argparse
import logging
import math
import sys

import globalvar
from config import CONFIG
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import init_system

LOGGER = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer
                            coordinates (0-800). Prompts if omitted.
  status               (st) System funds, riders and their state.
  orders               (o)  Details of all orders.
  riders               (r)  Event log of every rider.
  map                  (m)  ASCII map of riders and orders.
  step [n]                  Advance the simulation by n ticks (default 1).
  save [file]               Save the state as JSON (default dispatch_state.json).
  history              (h)  Show previously entered commands.
  help                 (?)  Show this help.
  quit                 (q)  Exit. 'exit' also works.
  !!                        Repeat the previous command.
"""

NO_TICK_COMMANDS = {"quit", "help", "history", "step"}


class DispatchApp:
    """Glue between user commands and the simulation components."""

    def __init__(self, config_path=None):
        """Initialise the simulation and all helper managers.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.manager = init_system(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the interactive main loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            command = None
            try:
                command, args = self.inputs.parse(line)
                self.handlers[command](args)
            except InputError as exc:
                print(f"Error: {exc}")
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                LOGGER.exception("Unexpected error for command %r", line)
                print("Unexpected internal error; state was preserved. "
                      "See dispatch.log for details.")
            if (globalvar.get_value("running", True)
                    and command not in NO_TICK_COMMANDS):
                self.advance_time()
        print("Goodbye.")

    def advance_time(self):
        """Advance one tick and try to dispatch any waiting orders."""
        self.manager.tick()
        for order in self.orders.pending_orders():
            rider, new_rider = self.orders.dispatch(order)
            if rider is not None:
                note = " (new rider recruited)" if new_rider else ""
                print(f"Order #{order.id} assigned to rider "
                      f"#{rider.rider_id}{note}.")

    def cmd_start(self, args):
        """Create an order, dispatch it and show the planned route.

        Args:
            args: Optional four coordinate tokens.
        """
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.read_coordinates()
        order = self.orders.create_order(coords)
        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        print(f"Order #{order.id}: restaurant ({rx},{ry}), "
              f"customer ({cx},{cy}).")

        rider, new_rider = self.orders.dispatch(order)
        if rider is None:
            print("No rider available and none could be recruited. "
                  "The order is waiting.")
            return
        print(f"New rider added: {'yes' if new_rider else 'no'}")
        print(f"Assigned to rider #{rider.rider_id} (state: "
              f"{rider.state_name}, {len(rider.orders)} order(s) held).")

        route = PathPlanner.plan(rider.position, order.res_pos)
        route += PathPlanner.plan(order.res_pos, order.cus_pos)
        full_route = [rider.position] + route
        print(self.display.render_route_info(rider, route))
        print(self.display.render_map(self.manager.riders,
                                      self.orders.active_orders(),
                                      full_route))

    def cmd_status(self, _args):
        """Print the system status snapshot."""
        print(self.display.render_status(self.manager.riders,
                                         self.manager.funds,
                                         self.manager.current_tick))

    def cmd_orders(self, _args):
        """Print the order table."""
        print(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, _args):
        """Print the rider event log."""
        print(self.display.render_rider_log(self.manager.riders))

    def cmd_map(self, _args):
        """Print the current ASCII map."""
        print(self.display.render_map(self.manager.riders,
                                      self.orders.active_orders()))

    def cmd_step(self, args):
        """Advance the simulation by a number of ticks.

        Args:
            args: Optional single integer count (1-1000).

        Raises:
            InputError: If the count is invalid.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise InputError(f"'{args[0]}' is not an integer") from exc
        if not 1 <= count <= 1000:
            raise InputError("step count must be between 1 and 1000")
        for _ in range(count):
            self.advance_time()
        print(f"Advanced {count} tick(s). Current tick: "
              f"{self.manager.current_tick}.")

    def cmd_save(self, args):
        """Save the system state to a JSON file.

        Args:
            args: Optional output file path.
        """
        path = args[0] if args else "dispatch_state.json"
        self.manager.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, _args):
        """Print the command history."""
        if not self.inputs.history:
            print("No commands entered yet.")
            return
        for index, text in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {text}")

    def cmd_help(self, _args):
        """Print the help text."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Stop the main loop."""
        globalvar.set_value("running", False)


def configure_logging():
    """Send detailed logs to ``dispatch.log`` in the working directory."""
    try:
        logging.basicConfig(
            filename="dispatch.log",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


def main(argv=None):
    """Parse arguments and run the simulator.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file")
    args = parser.parse_args(argv)
    configure_logging()
    app = DispatchApp(config_path=args.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
