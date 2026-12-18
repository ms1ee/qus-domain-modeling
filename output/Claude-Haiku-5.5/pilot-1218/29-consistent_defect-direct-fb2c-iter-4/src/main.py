"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import os
import sys
from typing import Callable, Dict, List

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import CONFIG, SystemManager, init_system, load_config

DEFAULT_STATE_FILE = "dispatch_state.json"
DEFAULT_CONFIG_FILE = "dispatch_config.json"
LOG_FILE = "dispatch.log"
MAX_TICKS_PER_COMMAND = 10000

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]   Place an order. Restaurant then customer
                              coordinates (integers 0-800). Prompts if omitted.
  status               [st]  Funds, riders, their state and active orders.
  orders               [o]   All orders with timing, distance and rider.
  riders               [r]   Status-change log of every rider.
  map                  [m]   ASCII map with riders and active orders.
  tick [n]             [t]   Advance the simulation by n ticks (default 1).
  save [file]          [sv]  Save state as JSON (default dispatch_state.json).
  load [file]          [ld]  Load state from JSON.
  history              [h]   Show command history. Use !! or !n to re-run.
  help                 [?]   Show this help.
  quit | exit          [q|x] Leave the simulator.
"""


def setup_logging(path: str = LOG_FILE) -> None:
    """Configure file logging; fall back to warnings on stderr on failure."""
    try:
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class App:
    """Interactive command loop tying together all modules."""

    def __init__(self, reader: Callable[[str], str] = input,
                 out: Callable[..., None] = print) -> None:
        """Initialize the system and command handlers.

        Args:
            reader: Callable used to read input lines.
            out: Callable used to print output.
        """
        self._out = out
        self.system: SystemManager = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "load": self.cmd_load,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def say(self, text: str) -> None:
        """Print a line of output."""
        self._out(text)

    def run(self) -> None:
        """Run the main command loop until the system stops running."""
        self.say("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_command("dispatch> ")
                if not line:
                    continue
                command, args = InputManager.parse(line)
                if not command:
                    continue
                self._handlers[command](args)
            except InputError as exc:
                self.say(f"Input error: {exc}")
            except Exception as exc:  # keep the simulator alive
                logger.exception("Unexpected error")
                self.say(f"Unexpected error: {exc}. Simulation state preserved.")
        self.say("Goodbye.")

    # ----- command handlers ------------------------------------------------

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and show the route map."""
        tokens = list(args)
        if not tokens:
            self.say("Enter restaurant_x restaurant_y customer_x customer_y "
                     "(integers 0-800), or blank to cancel:")
            line = self.inputs.read_line("coords> ")
            if not line:
                self.say("Order cancelled.")
                return
            tokens = line.split()
        rx, ry, cx, cy = InputManager.parse_coordinates(tokens)
        order = self.orders.create_order(rx, ry, cx, cy)
        rider, is_new = self.orders.assign_order(order)
        self.say(f"Order #{order.id}: restaurant input=({rx},{ry}) grid={order.res_pos}, "
                 f"customer input=({cx},{cy}) grid={order.cus_pos}, "
                 f"distance={order.distance}")
        if rider is None:
            self.say(f"No rider available (funds={self.system.funds}, recruiting "
                     f"needs >= {CONFIG['recruit_threshold']}). "
                     f"Order #{order.id} is pending.")
            return
        if is_new:
            self.say(f"New rider R{rider.rider_id} recruited "
                     f"(cost {CONFIG['recruit_cost']}); funds now {self.system.funds}.")
        route = PathPlanner.plan_route([rider.position, order.res_pos, order.cus_pos])
        length = PathPlanner.route_length(route)
        ticks = PathPlanner.estimate_ticks(length, rider.speed)
        self.say(f"Assigned to R{rider.rider_id} at {rider.position} "
                 f"(state: {STATE_NAMES.get(rider.state, '?')}, "
                 f"active orders: {len(rider.active_orders())})")
        self.say(f"Speed: {rider.speed} units/tick | Route: {length} units | "
                 f"Estimated time: {ticks} ticks")
        self.say(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, riders and their current orders."""
        self.say(self.display.format_status(
            self.system.funds, self.system.riders, self.system.tick,
            self.system.pending_order_count()))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details of all orders."""
        self.say(self.display.format_orders(self.system.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of all riders."""
        self.say(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.say(self.display.render_map(riders=self.system.riders,
                                         orders=self.system.orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = InputManager.parse_count(args, maximum=MAX_TICKS_PER_COMMAND)
        for _ in range(count):
            for order in self.system.advance_tick():
                self.say(f"[tick {self.system.tick}] Order #{order.id} delivered by "
                         f"R{order.rider_id} (time {order.time_taken}, "
                         f"efficiency {order.efficiency})")
        self.say(f"Advanced {count} tick(s). Current tick: {self.system.tick}, "
                 f"funds: {self.system.funds}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.say(f"Save failed: {exc}")
            return
        self.say(f"State saved to {path}.")

    def cmd_load(self, args: List[str]) -> None:
        """Load a simulation state from a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.load_state(path)
        except (OSError, ValueError) as exc:
            self.say(f"Load failed: {exc}")
            return
        self.say(f"State loaded from {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.history:
            self.say("(history is empty)")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.say(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        self.say(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.running = False


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    setup_logging()
    if os.path.exists(DEFAULT_CONFIG_FILE):
        load_config(DEFAULT_CONFIG_FILE)
    app = App()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
