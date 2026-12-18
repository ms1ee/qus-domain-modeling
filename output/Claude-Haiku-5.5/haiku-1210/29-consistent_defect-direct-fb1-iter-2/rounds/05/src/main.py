"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import math
import sys

import globalvar
from config import load_config
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

LOG_FILE = "dispatch.log"
CONFIG_FILE = "config.json"
STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-1000)
  status [st]              Funds, riders, and their order lists
  orders [o]               Details for all orders
  riders [r]               Status change log for every rider
  map [m]                  ASCII map with riders and active orders
  tick [n] [t]             Advance the simulation by n ticks (default 1)
  history [h]              Show command history ('!!' repeats the last one)
  save [path]              Save state as JSON
  load [path]              Load state from JSON
  help [?]                 Show this help
  quit [exit, q]           Exit the program"""


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path=CONFIG_FILE, input_func=input,
                 output=print):
        """Initialize the system and the interactive components.

        Args:
            config_path: Path to the JSON configuration file.
            input_func: Callable used to read user input.
            output: Callable used to print messages.
        """
        init_system(load_config(config_path))
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(input_func=input_func)
        self.say = output
        self.logger = logging.getLogger(__name__)
        self.commands = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until quit or end of input."""
        self.say("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_command("> ")
            except (EOFError, KeyboardInterrupt):
                self.say()
                break
            except InputError as exc:
                self.say(f"Input error: {exc}")
                continue
            try:
                command, args = self.inputs.parse(line)
                if command is None:
                    continue
                self.commands[command](args)
            except InputError as exc:
                self.say(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                self.logger.exception("Unexpected error handling '%s'", line)
                self.say("Unexpected error; attempting state recovery.")
                self.recover()
        self.say("Goodbye.")

    def recover(self):
        """Repair internal inconsistencies after an unexpected error."""
        issues = self.system.check_consistency(repair=True)
        for issue in issues:
            self.say(f"Recovered: {issue}")
        if not issues:
            self.say("No inconsistencies found.")

    def cmd_start(self, args):
        """Create an order, recruit if needed, assign, and run to delivery."""
        if not args:
            line = self.inputs.read_command(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            args = line.replace(",", " ").split()
        coords = self.inputs.parse_coordinates(args)
        order = self.orders.create_order((coords[0], coords[1]),
                                         (coords[2], coords[3]))

        new_riders = []
        while True:
            rider = self.system.recruit_rider_if_needed()
            if rider is None:
                break
            new_riders.append(rider)

        assigned = self.orders.assign_pending()
        mine = [rider for o, rider in assigned if o is order]
        self.say(f"Order #{order.id} created.")
        self.say(f"Restaurant grid position: {order.res_pos}   "
                 f"Customer grid position: {order.cus_pos}")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self.say(f"New rider(s) added: {ids}  "
                     f"(funds now {self.system.get_funds()})")
        else:
            self.say("No new rider was added.")
        if not mine:
            self.say("Order is pending: no rider is available and funds are "
                     "insufficient to recruit one.")
            return
        rider = mine[0]
        self.say(f"Assigned to rider #{rider.rider_id} "
                 f"(distance to restaurant "
                 f"{PathPlanner.euclidean(rider.position(), order.res_pos):.1f}).")

        route = PathPlanner.route_points(rider.position(), order.res_pos)
        route += PathPlanner.route_points(order.res_pos, order.cus_pos)[1:]
        length = PathPlanner.path_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed else 0
        self.say(f"Speed: {rider.speed} units/tick   Route length: {length} "
                 f"units   Estimated time: {eta} ticks")
        active = [o for o in globalvar.get_value("orders") if
                  o.status != "completed"]
        self.say(self.display.render_map(self.system.riders(), active, route))

        max_ticks = int(self.system.config.get("max_ticks_per_order", 10000))
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.system.advance_tick()
            ticks += 1
        if order.status == "completed":
            self.say(f"Order #{order.id} delivered by rider #{rider.rider_id} "
                     f"in {order.time_taken} ticks (distance {order.distance}, "
                     f"efficiency {order.efficiency} units/tick).")
        else:
            self.say(f"Warning: order #{order.id} not completed after "
                     f"{max_ticks} ticks.")
        for issue in self.system.check_consistency(repair=True):
            self.say(f"Recovered: {issue}")

    def cmd_status(self, args):
        """Print the system status snapshot."""
        self.say(self.display.format_status(
            self.system.get_funds(), self.system.riders(),
            self.system.current_tick(), len(self.orders.pending_orders())))

    def cmd_orders(self, args):
        """Print the order table."""
        self.say(self.display.format_orders(globalvar.get_value("orders")))

    def cmd_riders(self, args):
        """Print the rider status change history."""
        self.say(self.display.format_rider_logs(self.system.riders()))

    def cmd_map(self, args):
        """Print the ASCII map with riders and active orders."""
        active = [o for o in globalvar.get_value("orders") if
                  o.status != "completed"]
        self.say(self.display.render_map(self.system.riders(), active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise InputError("tick count must be between 1 and 1000")
        for _ in range(count):
            self.system.advance_tick()
        self.say(f"Advanced {count} tick(s). Current tick: "
                 f"{self.system.current_tick()}")

    def cmd_history(self, args):
        """Print the command history."""
        lines = self.inputs.history_lines()
        self.say("\n".join(lines) if lines else "No history yet.")

    def cmd_save(self, args):
        """Save the system state to a JSON file."""
        path = args[0] if args else STATE_FILE
        try:
            self.system.save_state(path)
            self.say(f"State saved to {path}.")
        except OSError as exc:
            self.say(f"Could not save state: {exc}")

    def cmd_load(self, args):
        """Load the system state from a JSON file."""
        path = args[0] if args else STATE_FILE
        try:
            self.system.load_state(path)
            self.say(f"State loaded from {path}.")
        except OSError as exc:
            self.say(f"Could not read state file: {exc}")
        except ValueError as exc:
            self.say(f"Could not load state: {exc}")

    def cmd_help(self, args):
        """Print the command help text."""
        self.say(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop."""
        self.system.stop()


def main(argv=None):
    """Configure logging, create the application, and run it.

    Args:
        argv: Optional argument list; the first item may be a config path.

    Returns:
        Process exit code.
    """
    argv = sys.argv[1:] if argv is None else argv
    try:
        logging.basicConfig(
            filename=LOG_FILE, level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    config_path = argv[0] if argv else CONFIG_FILE
    app = DispatchApp(config_path=config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
