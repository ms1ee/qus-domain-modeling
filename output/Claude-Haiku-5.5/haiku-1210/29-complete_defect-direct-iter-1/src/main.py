"""Entry point and command-line interface for the dispatch simulator.

Run with ``python src/main.py`` from the project root.
"""

import logging
import os
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order_model import STATUS_COMPLETED
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Enter restaurant and customer coordinates (0-800).
                           Runs the simulation until the order is delivered
                           and shows the rider's route map.
  status [st]              Show system funds, riders, and their orders.
  orders [o]               Show all orders with time, distance and rider.
  riders [r]               Show every rider status change event.
  map [m]                  Show the ASCII map with riders and open orders.
  save                     Save settings, riders and orders to data/state.json.
  history                  Show previously executed commands.
  !!                       Repeat the last command.
  help [h, ?]              Show this help text.
  quit [q, exit]           Exit the program."""


def setup_logging():
    """Configure file logging. Failures fall back to silent logging."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    try:
        os.makedirs(config.LOG_DIR, exist_ok=True)
        handler = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    except OSError:
        root.addHandler(logging.NullHandler())


class Simulator:
    """Interactive command loop that drives the simulation.

    Args:
        input_func: Callable used to read commands.
        output: Callable used to print output.
    """

    def __init__(self, input_func=input, output=print):
        self.input = input_func
        self.out = output
        self.system = None
        self.display = DisplayManager()
        self.inputs = InputManager()
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def boot(self):
        """Load configuration and initialise the system state."""
        config.load_config()
        self.system = init_system()

    def run(self):
        """Run the main command loop until the system stops."""
        self.boot()
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.input("sim> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            self.dispatch(line)
        self.out("Goodbye.")

    def dispatch(self, line):
        """Parse and execute one command line, recovering from errors.

        Args:
            line: Raw input line.
        """
        command, rest, error = self.inputs.parse_command(line)
        if error:
            self.out(error)
            return
        if command is None:
            return
        if command == "repeat":
            if not self.inputs.history:
                self.out("No previous command to repeat.")
                return
            previous = self.inputs.history[-1]
            command, rest, error = self.inputs.parse_command(previous)
            if error:
                self.out(error)
                return
        handler = self._handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{command}'.")
            return
        if command != "history":
            self.inputs.record(command + (" " + rest if rest else ""))
        try:
            handler(rest)
        except Exception as exc:  # pylint: disable=broad-except
            logger.exception("Command '%s' failed", command)
            self.out(f"Error: {exc}. The system state has been preserved.")

    def _find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        if rider_id is None:
            return None
        return self.system.get_rider(rider_id)

    def cmd_start(self, rest):
        """Accept an order, run delivery to completion and show the route.

        Args:
            rest: Optional text containing the four coordinates.
        """
        if rest.strip():
            try:
                coords = self.inputs.parse_coordinate_list(rest)
            except ValueError as exc:
                self.out(f"Invalid input: {exc}")
                return
        else:
            coords = self.inputs.prompt_coordinates(self.input, self.out)
        if coords is None:
            self.out("Order entry cancelled.")
            return

        rx, ry, cx, cy = coords
        riders_before = {r.rider_id for r in self.system.riders}
        orders = self.system.order_manager
        self.system.recruit_riders()
        order = orders.create_order((rx, ry), (cx, cy))
        orders.assign_pending()
        rider = self._find_rider(order.rider_id)

        limit = config.SETTINGS["max_ticks_per_order"]
        elapsed = 0
        while order.status != STATUS_COMPLETED and elapsed < limit:
            self.system.step()
            elapsed += 1
            if rider is None:
                rider = self._find_rider(order.rider_id)

        issues = self.system.check_consistency()
        for issue in issues:
            self.out(f"Warning: {issue}")

        if order.status != STATUS_COMPLETED:
            self.out(f"Order #{order.id} is not delivered after {elapsed} ticks "
                     f"(status: {order.status}). It remains in the system.")
            return

        new_riders = [r.rider_id for r in self.system.riders if r.rider_id not in riders_before]
        new_text = f"yes (rider #{new_riders[0]})" if new_riders else "no"
        self.out(f"Order #{order.id} accepted and delivered.")
        self.out(f"  Restaurant : input ({rx}, {ry}) -> grid centre "
                 f"({order.res_center[0]}, {order.res_center[1]})")
        self.out(f"  Customer   : input ({cx}, {cy}) -> grid centre "
                 f"({order.cus_center[0]}, {order.cus_center[1]})")
        self.out(f"  New rider added: {new_text}")
        if rider is not None:
            self.out(f"  Assigned rider : #{rider.rider_id}, speed {rider.speed} units/tick")
        efficiency = order.efficiency
        eff_text = "n/a" if efficiency is None else f"{efficiency:.2f} units/tick"
        self.out(f"  Time: created tick {order.start_tick}, pickup tick {order.pickup_tick}, "
                 f"delivered tick {order.complete_tick}, taken {order.time_taken} ticks")
        self.out(f"  Distance: {order.distance} units, efficiency {eff_text}")

        route = []
        if rider is not None:
            trail = list(rider.trail)
            route = trail[-(elapsed + 1):]
        self.out("Route map:")
        self.out(self.display.render_map(self.system.riders, self.system.order_manager and
                                         globalvar.get_value("orders", []), route=route))

    def cmd_status(self, _rest):
        """Print the system status snapshot."""
        self.out(self.display.format_status(
            self.system.tick,
            self.system.funds,
            self.system.riders,
            self.system.order_manager.pending_count(),
        ))

    def cmd_orders(self, _rest):
        """Print the table of all orders."""
        self.out(self.display.format_orders(globalvar.get_value("orders", [])))

    def cmd_riders(self, _rest):
        """Print every rider status-change event."""
        self.out(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, _rest):
        """Print the current ASCII map."""
        self.out(self.display.render_map(self.system.riders, globalvar.get_value("orders", [])))

    def cmd_save(self, _rest):
        """Persist the current state to the JSON state file."""
        try:
            path = self.system.save_state()
        except OSError as exc:
            self.out(f"Could not save state: {exc}")
            return
        self.out(f"State saved to {path}")

    def cmd_history(self, _rest):
        """Print previously executed commands."""
        if not self.inputs.history:
            self.out("No commands in history.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            self.out(f"  {index:>3}  {line}")

    def cmd_help(self, _rest):
        """Print command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, _rest):
        """Stop the main loop."""
        self.system.stop()


def main():
    """Program entry point.

    Returns:
        Process exit code.
    """
    setup_logging()
    simulator = Simulator()
    try:
        simulator.run()
    except Exception:  # pylint: disable=broad-except
        logger.exception("Fatal error")
        print("A fatal error occurred. See the log file for details.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
