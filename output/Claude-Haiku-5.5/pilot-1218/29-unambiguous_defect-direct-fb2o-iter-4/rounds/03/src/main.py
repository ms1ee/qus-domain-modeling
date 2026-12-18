"""Command-line entry point for the Food Delivery Order Dispatch System.

Each iteration of the main loop reads one command, executes it and then
advances the simulation by one tick.
"""

import logging
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

LOG_FILE = "dispatch.log"
logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant and customer coordinates 0-800)
  status  (s)          Show funds, time, riders and their orders
  orders  (o)          Show all orders
  riders  (r)          Show every rider status change
  map     (m)          Show the ASCII map
  wait [n]  (w)        Advance the simulation n ticks (default 1)
  history              Show command history ('!!' repeats the last command)
  help  (h, ?)         Show this help
  quit / exit (q, e)   Save state and exit"""


class DispatchApp:
    """Interactive application wiring all modules together.

    Args:
        config (dict | None): Optional system parameter overrides.
    """

    def __init__(self, config=None):
        """Initialize the system and its helper components.

        Args:
            config (dict | None): Optional parameter overrides.
        """
        self.manager = init_system(config)
        self.planner = PathPlanner()
        self.orders = OrderManager(self.planner)
        self.display = DisplayManager()
        self.inp = InputManager()

    def banner(self):
        """Print the welcome message.

        Returns:
            None
        """
        print("Food Delivery Order Dispatch System")
        print("Type 'help' for commands.")

    def _ask(self, prompt):
        """Prompt for a line of input, returning an empty string on EOF.

        Args:
            prompt (str): Prompt text.

        Returns:
            str: User input.
        """
        line = self.inp.read_line(prompt)
        return line or ""

    def run(self):
        """Run the main loop until the user quits or input ends.

        Returns:
            None
        """
        self.banner()
        while self.manager.running:
            line = self.inp.read_line("[t=%d] dispatch> " % self.manager.time)
            if line is None:
                self.manager.stop()
                break
            command, args = InputManager.parse_command(line)
            try:
                self.execute(command, args)
            except ValueError as exc:
                print("Input error: %s" % exc)
            except Exception as exc:
                logger.exception("command '%s' failed", command)
                print("Unexpected error: %s (system state preserved)" % exc)
                issues = self.manager.check_consistency()
                if issues:
                    logger.warning("consistency issues: %s", issues)
            if self.manager.running:
                self.manager.tick()
        self.shutdown()

    def execute(self, command, args):
        """Dispatch a parsed command to its handler.

        Args:
            command (str): Normalized command name.
            args (list[str]): Argument tokens.

        Returns:
            None
        """
        if command == "":
            return
        if command == "start":
            self.cmd_start(args)
        elif command == "status":
            self.cmd_status()
        elif command == "orders":
            print(self.display.orders_text(self.manager.orders))
        elif command == "riders":
            print(self.display.riders_log_text(self.manager.riders))
        elif command == "map":
            print(self.display.render_map(self.manager.riders, self.manager.orders))
        elif command == "wait":
            count = InputManager.parse_positive_int(args, default=1)
            for _ in range(count):
                self.manager.tick()
            print("Advanced %d tick(s); now t=%d" % (count, self.manager.time))
        elif command == "history":
            lines = self.inp.history_lines()
            print("\n".join(lines) if lines else "History is empty.")
        elif command == "help":
            print(HELP_TEXT)
        elif command in ("quit", "exit"):
            self.manager.stop()
            print("Goodbye.")
        else:
            print("Unknown command '%s'. Type 'help' for a list of commands." % command)

    def cmd_start(self, args):
        """Create and dispatch an order, then show the assigned route.

        Args:
            args (list[str]): Optional four coordinate tokens; prompted if empty.

        Returns:
            None
        """
        tokens = args if args else self._ask(
            "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        values = InputManager.parse_coordinates(tokens)
        order = self.orders.create_order(values)
        rider, recruited = self.orders.dispatch(order)
        route = self.planner.plan_multi(
            (rider.x, rider.y), [order.res_pos, order.cus_pos], exclude=rider)
        route_points = [(rider.x, rider.y)] + route
        length = self.planner.path_length((rider.x, rider.y), route)
        eta = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        print("Order #%d accepted." % order.id)
        print("  Restaurant grid position: (%d, %d)" % order.res_pos)
        print("  Customer grid position:   (%d, %d)" % order.cus_pos)
        print("  New rider recruited: %s" % ("yes" if recruited else "no"))
        print("  Assigned rider: #%d (speed %d units/tick)" % (rider.rider_id, rider.speed))
        print("  Route length: %d units, estimated time: %d tick(s)" % (length, eta))
        print(self.display.render_map(self.manager.riders, self.manager.orders,
                                      route_points))

    def cmd_status(self):
        """Print the system status snapshot.

        Returns:
            None
        """
        issues = self.manager.check_consistency()
        print(self.display.status_text(self.manager.funds, self.manager.time,
                                       self.manager.riders, issues))

    def shutdown(self):
        """Save the system state before exiting.

        Returns:
            None
        """
        try:
            path = self.manager.save_state()
            print("State saved to %s" % path)
        except OSError as exc:
            logger.error("could not save state: %s", exc)
            print("Warning: could not save state (%s)" % exc)


def main(argv=None):
    """Program entry point.

    Args:
        argv (list[str] | None): Command-line arguments; an optional first
            argument is a JSON configuration file path.

    Returns:
        int: Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(filename=LOG_FILE, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = None
    if argv:
        try:
            config = SystemManager.load_config(argv[0])
        except (OSError, ValueError) as exc:
            print("Warning: could not load config (%s); using defaults." % exc)
    app = DispatchApp(config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
