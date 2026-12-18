"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
Each command issued advances simulated time by one tick where applicable;
'start' advances one tick and 'wait [n]' advances n ticks.
"""

import logging
import math
import sys
from typing import Callable, Dict, List

from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputManager, parse_command
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system, load_config

CONFIG_FILE = "config.json"
LOG_FILE = "simulator.log"
MAX_WAIT_TICKS = 1000

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, range 0-800)
  status  (s)          Show funds, riders and their orders
  orders  (o)          Show all orders with timing and assigned rider
  riders  (r)          Show every recorded rider status change
  map     (m)          Show the ASCII map with riders and active orders
  wait [n] (w)         Advance time by n ticks (default 1)
  history (hist)       Show commands entered this session
  help    (h, ?)       Show this help
  quit    (q, exit)    Save state and exit
"""


class Simulator:
    """Wires the managers together and runs the interactive loop."""

    def __init__(self) -> None:
        """Initialise global state and all manager objects."""
        init_system(load_config(CONFIG_FILE))
        self.system = SystemManager()
        self.order_mgr = OrderManager(self.system)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print(HELP_TEXT)
        while get_value("running", False):
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                set_value("running", False)
                break
            if not line:
                continue
            try:
                name, args = parse_command(line)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.handlers[name](args)
            except (ValueError, RuntimeError) as exc:
                print(f"Error: {exc}")
                logging.getLogger(__name__).warning("Command '%s' failed: %s", line, exc)
                continue
            except Exception:  # error recovery: keep the simulator running
                logging.getLogger(__name__).exception("Unexpected failure in '%s'", line)
                print("Internal error occurred; the system state has been preserved.")
                continue
            if name == "start":
                self.system.step()
        path = self.system.save_state()
        print(f"State saved to {path}. Goodbye.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the planned route."""
        coords = self.inputs.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        order = self.order_mgr.create_order(coords)
        rider, new_rider = self.order_mgr.assign_order(order)
        route = self.planner.plan_order_route(
            (rider.x, rider.y), order.res_pos, order.cus_pos) or [(rider.x, rider.y)]
        eta = math.ceil(self.planner.path_length(route) / rider.speed)
        print(f"Order {order.id} created at tick {order.start_time}.")
        print(f"Restaurant: input {order.raw_restaurant} -> grid {order.res_pos}")
        print(f"Customer:   input {order.raw_customer} -> grid {order.cus_pos}")
        if new_rider:
            print(f"New rider recruited: rider {rider.rider_id} (cost deducted, funds {self.system.funds})")
        else:
            print(f"Assigned to existing rider {rider.rider_id}")
        print(f"Rider {rider.rider_id} speed: {rider.speed} units/tick; "
              f"pickup at ({rider.x},{rider.y}) on the street.")
        print(self.display.route_summary(route, rider.speed) + f" (~{eta} ticks)")
        print(self.display.render_map(route=route, orders=[order]))

    def cmd_status(self, _args: List[str]) -> None:
        """Print the system snapshot and any consistency issues."""
        riders = get_value("riders", [])
        active = sum(1 for o in get_value("orders", []) if o.status != "completed")
        print(self.display.status_text(self.system.funds, int(get_value("tick", 0)),
                                       riders, active))
        issues = self.system.check_consistency()
        if issues:
            print("Consistency warnings:")
            for issue in issues:
                print(f"  - {issue}")

    def cmd_orders(self, _args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.orders_text(get_value("orders", [])))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print the status change log for all riders."""
        print(self.display.riders_text(get_value("riders", [])))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map())

    def cmd_wait(self, args: List[str]) -> None:
        """Advance the simulation by a number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("wait expects an integer number of ticks") from None
        if not 1 <= count <= MAX_WAIT_TICKS:
            raise ValueError(f"wait count must be between 1 and {MAX_WAIT_TICKS}")
        for _ in range(count):
            self.system.step()
        print(f"Advanced {count} tick(s); current tick is {get_value('tick', 0)}.")

    def cmd_history(self, _args: List[str]) -> None:
        """Print the commands entered in this session."""
        print(self.inputs.history_text())

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        set_value("running", False)


def main() -> int:
    """Configure logging, then run the simulator.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        Simulator().run()
    except KeyboardInterrupt:
        print()
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
