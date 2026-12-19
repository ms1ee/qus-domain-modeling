"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from input_manager import InputError, InputManager
from order import NoRiderAvailableError, OrderManager
from path_planner import PathPlanner
from system import STATE_FILE, SystemManager, init_system

logger = logging.getLogger("dispatch")

LOG_FILE = "dispatch.log"

BANNER = """\
==========================================
  Food Delivery Order Dispatch Simulator
==========================================
Type 'help' for the list of commands.
"""

HELP_TEXT = """\
Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Without arguments you will be prompted.
  status (s)           Funds, tick, and every rider's state and orders.
  orders (o)           Details for all orders.
  riders (r)           Event log of every rider status change.
  map (m)              Show the ASCII street map.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file]          Save configuration, riders and orders as JSON.
  history              Show command history; re-run an entry with !<n>.
  help (h, ?)          Show this help.
  quit (q, exit)       Exit the program.
"""


def setup_logging(path: str = LOG_FILE) -> None:
    """Send diagnostic logs to a file so the console stays clean."""
    try:
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.CRITICAL)


class DispatchApp:
    """Interactive application wiring the managers to the command set."""

    def __init__(self, reader: Callable[[str], str] = input) -> None:
        """Initialise the system state and build the command table."""
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inp = InputManager(reader=reader)
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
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

    def run(self) -> None:
        """Run the main command loop until quit or end of input."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inp.read_command()
                if not line:
                    continue
                command, args = self.inp.parse_command(line)
                handler = self.handlers.get(command)
                if handler is None:
                    print(f"Unknown command '{line}'. Type 'help' for the command list.")
                    continue
                handler(args)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\nCancelled. Type 'quit' to exit.")
            except InputError as exc:
                print(f"Input error: {exc}")
            except NoRiderAvailableError as exc:
                print(f"Order rejected: {exc}")
            except Exception:  # noqa: BLE001 - keep the console alive
                logger.exception("Unexpected error while handling command")
                print("An unexpected error occurred. Checking system consistency...")
                for problem in self.system.check_consistency():
                    print(f"  WARNING: {problem}")
        print("Simulation ended.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create and assign an order, showing the planned route."""
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            print("Usage: start <rest_x> <rest_y> <cust_x> <cust_y>")
            coords: Optional[List[int]] = self.inp.prompt_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return
        res = (coords[0], coords[1])
        cus = (coords[2], coords[3])
        order, rider, recruited = self.orders.submit(res, cus)
        waypoints = PathPlanner.plan_route(rider.pos(), [order.res_pos, order.cus_pos])
        print(f"Order #{order.id} created.")
        if recruited:
            cost = self.system.config["recruit_cost"]
            print(f"New rider #{rider.rider_id} recruited (cost {cost}). Funds: {self.system.funds}")
        print(self.display.route_report(order, rider, waypoints))
        print(self.display.render_map(route_points=[rider.pos()] + waypoints))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.status_report())

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.orders_report())

    def cmd_riders(self, args: List[str]) -> None:
        """Print the rider event log."""
        print(self.display.riders_report())

    def cmd_map(self, args: List[str]) -> None:
        """Print the current ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation clock."""
        count = self.inp.parse_tick_count(args)
        completed_before = self.orders.completed_count()
        for _ in range(count):
            self.system.advance_tick()
        completed = self.orders.completed_count() - completed_before
        print(
            f"Advanced {count} tick(s). Now at tick {self.system.tick}. "
            f"Orders completed: {completed}."
        )
        for problem in self.system.check_consistency():
            print(f"WARNING: {problem}")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file."""
        path = args[0] if args else STATE_FILE
        try:
            saved = self.system.save_state(path)
            print(f"State saved to {saved}")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        history = self.inp.history
        if not history:
            print("No command history yet.")
            return
        for index, line in enumerate(history, 1):
            print(f"  {index:>3}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")


def main() -> int:
    """Program entry point.

    Returns:
        Process exit code.
    """
    setup_logging()
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
