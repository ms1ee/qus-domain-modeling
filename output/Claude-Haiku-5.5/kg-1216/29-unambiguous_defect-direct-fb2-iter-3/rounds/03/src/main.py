"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop is one simulated tick: the loop reads a
command, executes it, and then advances the clock by one unit so that riders
move along their routes.

Usage:
    python src/main.py [--config path/to/config.json] [--debug]
"""

import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from rider import STATE_NAMES
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_WAIT_TICKS = 1000

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Grid: 8x8 cells of 100x100 units (0-800). Type 'help' for commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  create an order (restaurant then customer, 0-800)   shortcut: n, new
  status               funds, time and the status of every rider          shortcut: st
  orders               details of every order                             shortcut: o
  riders               status-change log of every rider                   shortcut: r
  map                  ASCII map with riders and active orders            shortcut: m
  wait [n]             advance n extra ticks (default 1, max 1000)        shortcut: t, tick
  save [path]          save state as JSON (default dispatch_state.json)   
  help                 show this help                                     shortcut: h, ?
  quit                 exit the program                                   shortcut: q, exit
History: '!!' repeats the last command, '!n' repeats history entry n.
Every command is followed by one simulation tick."""


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self, reader=None, output=None, config_path=None):
        """Create the application and initialise the system state.

        Args:
            reader: Optional line reader (defaults to ``input``).
            output: Optional output function (defaults to ``print``).
            config_path: Optional JSON configuration file to load.
        """
        init_system()
        self.out = output or print
        self.system = SystemManager()
        if config_path:
            try:
                self.system.load_config(config_path)
            except (OSError, ValueError) as exc:
                self.out(f"Warning: could not load configuration '{config_path}': {exc}")
        self.order_manager = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager(reader)
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self):
        """Run the main simulation loop until the user quits or input ends."""
        self.out(BANNER)
        while self.system.running:
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                self.system.stop()
                break

            if line:
                try:
                    self.execute(line)
                except ValueError as exc:
                    self.out(f"Input error: {exc}")
                except RuntimeError as exc:
                    self.out(f"Error: {exc}")
                except Exception:  # keep the simulator alive on unexpected faults
                    logger.exception("Unexpected failure while executing a command")
                    self.out("Unexpected internal error. The system state has been checked.")
                    self._check_and_repair()

            if self.system.running:
                self._advance(1)

        self.out("Simulation ended. Goodbye.")

    def execute(self, line):
        """Expand shortcuts, record history and dispatch one command."""
        expanded = self.inp.expand(line)
        self.inp.record(expanded)
        command, args = self.inp.parse(expanded)
        self._handlers[command](args)

    def _advance(self, ticks):
        """Advance the simulation clock and verify consistency afterwards."""
        for _ in range(ticks):
            self.system.tick()
        self._check_and_repair()

    def _check_and_repair(self):
        """Detect inconsistent state, repair it and report what was fixed."""
        issues = self.system.check_consistency()
        if not issues:
            return
        self.out("Warning: state inconsistency detected:")
        for issue in issues:
            self.out(f"  - {issue}")
        for message in self.system.repair_state():
            self.out(f"  repaired: {message}")
        logger.warning("State inconsistencies repaired: %s", issues)

    def _cmd_start(self, args):
        """Create an order, assign it and show the route and the estimate."""
        if not args:
            args = self.inp.read_line("Restaurant x y, customer x y: ").replace(",", " ").split()
        coords = self.inp.parse_coordinates(args)
        order = self.order_manager.create_order(coords)
        rider, recruited = self.order_manager.assign_order(order)

        rx, ry = order.res_pos
        cx, cy = order.cus_pos
        self.out(f"Order #{order.id} accepted.")
        self.out(f"  Restaurant grid point : ({rx}, {ry})")
        self.out(f"  Customer grid point   : ({cx}, {cy})")
        if recruited:
            self.out(
                f"  New rider #{rider.rider_id} recruited "
                f"(cost {self.system.config['recruit_cost']}, funds now {self.system.funds})."
            )
        else:
            self.out(f"  Assigned to rider #{rider.rider_id} (no new rider needed).")
        nodes, ticks, units = self.display.estimate_route(rider, order)
        self.out(f"  Rider speed           : {rider.speed} units/tick")
        self.out(f"  Orders ahead in queue : {len(rider.orders) - 1}")
        self.out(f"  Estimated delivery    : {ticks} ticks ({units} units, queue not included)")
        self.out(self.display.render_map(self.system.riders, self.order_manager.active_orders(), nodes))

    def _cmd_status(self, args):
        """Print funds, clock and the state of every rider."""
        self.out(self.display.format_status(self.system.funds, self.system.time, self.system.riders))

    def _cmd_orders(self, args):
        """Print details for every order."""
        self.out(self.display.format_orders(self.order_manager.all_orders()))

    def _cmd_riders(self, args):
        """Print the status-change log of every rider."""
        self.out(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Print the ASCII map of riders and active orders."""
        self.out(self.display.render_map(self.system.riders, self.order_manager.active_orders()))

    def _cmd_wait(self, args):
        """Advance the simulation by extra ticks."""
        count = self.inp.parse_count(args, default=1, maximum=MAX_WAIT_TICKS)
        self._advance(count)
        self.out(f"Advanced {count} tick(s). Current time: {self.system.time}.")

    def _cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise RuntimeError(f"could not save state to '{path}': {exc}") from None
        self.out(f"State saved to {path}.")

    def _cmd_help(self, args):
        """Print the command reference."""
        self.out(HELP_TEXT)

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()
        self.out("Exiting...")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(
        level=logging.DEBUG if "--debug" in args else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config_path = None
    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args):
            print("Error: --config requires a file path")
            return 2
        config_path = args[index + 1]

    app = DispatchApp(config_path=config_path)
    app.run()
    logger.debug("Final funds: %s", globalvar.get_value("funds"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
