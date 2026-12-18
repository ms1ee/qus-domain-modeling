"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config.json]`` or ``python -m src.main``.
Every loop iteration represents one simulated tick.
"""

import logging
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import config  # noqa: E402
import globalvar  # noqa: E402
import system  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Each command advances simulated time by 1 tick."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the coordinates if omitted.
  status (s)           Show system funds and every rider's status.
  orders (o)           Show all orders with time, distance and rider.
  riders (r)           Show the status-change log for all riders.
  map (m)              Show the ASCII map with riders and orders.
  tick [n] (t)         Advance simulated time by n ticks (default 1).
  save [path]          Save parameters, riders and orders as JSON.
  history              List previously entered commands.
  !! / !n              Re-run the last command / command number n.
  help (h, ?)          Show this help.
  quit (q) / exit (x)  Leave the program.
"""


class Application:
    """Wires the managers together and runs the command loop.

    Attributes:
        system: SystemManager controlling funds, riders and time.
        orders: OrderManager handling creation and assignment.
        display: DisplayManager for all text output.
        inputs: InputManager for parsing and history.
        planner: PathPlanner used for route previews.
    """

    def __init__(self, config_path=None):
        """Initialise the system and all managers.

        Args:
            config_path: Optional JSON configuration file path.
        """
        if config_path and os.path.exists(config_path):
            try:
                config.load_config(config_path)
            except (OSError, ValueError) as exc:
                logger.warning("Ignoring configuration %s: %s",
                               config_path, exc)
        system.init_system()
        self.system = system.SystemManager()
        self.orders = OrderManager(recruiter=self.system.recruit_rider)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the main loop until the user quits or input ends."""
        print(WELCOME)
        while globalvar.get_value("running"):
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                text, advance = self.execute(line)
            except InputError as exc:
                print(f"Input error: {exc}")
                continue
            except Exception:  # keep the simulator alive on any failure
                logger.exception("Unexpected error while executing %r", line)
                print("An internal error occurred; state was recovered. "
                      "Please try again.")
                self._recover_state()
                continue
            if text:
                print(text)
            if advance and globalvar.get_value("running"):
                self._safe_tick()
        print("Simulation ended.")

    def execute(self, line):
        """Parse and run one command line.

        Args:
            line: Raw user input.

        Returns:
            tuple[str, bool]: Output text and whether one tick should elapse.

        Raises:
            InputError: For unknown commands or invalid arguments.
        """
        resolved = self.inputs.resolve_history(line)
        self.inputs.record(resolved)
        command, args = self.inputs.parse_command(resolved)
        handler = self._handlers.get(command)
        if handler is None:
            raise InputError(
                f"unknown command '{command}'. Type 'help' for the list.")
        return handler(args)

    def _safe_tick(self):
        """Advance one tick, recovering the state if something fails."""
        try:
            self.system.tick()
        except Exception:
            logger.exception("Tick failed")
            self._recover_state()

    @staticmethod
    def _recover_state():
        """Repair inconsistent rider states after an unexpected error."""
        for rider in globalvar.get_value("riders") or []:
            rider.orders = [o for o in rider.orders
                            if o.status != "completed"]
            if not rider.orders:
                rider.state = config.STATE_IDLE
                rider.special_case = False
                rider.wait_ticks = 0

    def _cmd_start(self, args):
        """Create and assign an order, then show the planned route."""
        if not args:
            args = self.inputs.read_coordinates()
        coords = self.inputs.parse_coordinates(args)
        try:
            order, rider, added = self.orders.submit(coords)
        except RuntimeError as exc:
            raise InputError(str(exc)) from None
        stops = [order.res_pos, order.cus_pos]
        route = self.planner.plan_route(rider.position, stops)
        path = [rider.position] + route
        distance = len(route) * config.CELL_SIZE
        eta = math.ceil(distance / rider.speed) if rider.speed else 0
        recruit_text = ("Yes, a new rider was recruited (cost "
                        f"{config.RECRUIT_COST})" if added
                        else "No, an existing rider was assigned")
        lines = [
            f"Order #{order.id} accepted at tick {order.created_tick}.",
            f"Restaurant grid point: {order.res_pos}",
            f"Customer grid point:   {order.cus_pos}",
            f"New rider added: {recruit_text}",
            f"Assigned rider: #{rider.rider_id} | speed {rider.speed} "
            f"units/tick | status {rider.state_name} | "
            f"orders {len(rider.orders)}",
            f"Route distance: {distance} units | estimated time: {eta} ticks",
            "Route map:",
            self.display.render_map(path=path),
        ]
        return "\n".join(lines), True

    def _cmd_status(self, args):
        """Show funds and all rider states."""
        text = self.display.format_status(
            self.system.funds, self.system.tick_count,
            globalvar.get_value("riders") or [])
        return text, True

    def _cmd_orders(self, args):
        """Show details for every order."""
        text = self.display.format_orders(self.orders.all_orders(),
                                          self.system.tick_count)
        return text, True

    def _cmd_riders(self, args):
        """Show the status-change log for every rider."""
        text = self.display.format_riders(
            globalvar.get_value("riders") or [])
        return text, True

    def _cmd_map(self, args):
        """Show the ASCII map with riders and open orders."""
        return self.display.render_map(), True

    def _cmd_tick(self, args):
        """Advance simulated time by a number of ticks."""
        count = self.inputs.parse_optional_int(args, 1, 1, 1000, "tick count")
        for _ in range(count):
            self._safe_tick()
        return (f"Advanced {count} tick(s). Current tick: "
                f"{self.system.tick_count}"), False

    def _cmd_save(self, args):
        """Persist the system state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise InputError(f"could not save state: {exc}") from None
        return f"State saved to {path}", True

    def _cmd_history(self, args):
        """List executed commands."""
        return self.inputs.format_history(), False

    def _cmd_help(self, args):
        """Show the command help."""
        return HELP_TEXT, False

    def _cmd_quit(self, args):
        """Stop the simulation."""
        self.system.stop()
        return "Goodbye.", False


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list. The first element may be a path to a
            JSON configuration file.

    Returns:
        int: Process exit status.
    """
    logging.basicConfig(
        level=os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    argv = sys.argv[1:] if argv is None else argv
    config_path = (argv[0] if argv
                   else os.environ.get("DISPATCH_CONFIG", "config.json"))
    app = Application(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
