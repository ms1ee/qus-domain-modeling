"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``

Simulated time advances one tick per ``tick [n]`` command; every tick moves
all riders once and processes pickups and deliveries.
"""

import logging
import math
import sys
from typing import Callable, Dict, List, Sequence

import config
from display import DisplayManager
from globalvar import get_value
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from rider import Rider, STATE_NAMES
from order_model import Order
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = "=== Food Delivery Order Dispatch System ==="

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800) and assign a rider
  status (s)           Show system funds, riders and their order lists
  orders (o)           Show details for all orders
  riders (r)           Show the status-change log of every rider
  map (m)              Show the ASCII map with riders and active orders
  tick (t) [n]        Advance the simulation by n ticks (default 1)
  save (w)             Save system state to a JSON file
  history              Show recent commands
  help (h, ?)          Show this help
  quit (q), exit       Exit the program"""


def build_route_points(rider: Rider, order: Order) -> List[tuple]:
    """Return the planned route: rider -> restaurant -> customer."""
    points = [rider.position]
    points.extend(PathPlanner.plan(rider.position, order.res_pos))
    points.extend(PathPlanner.plan(order.res_pos, order.cus_pos))
    return points


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, input_func: Callable[[str], str] = input) -> None:
        """Create the application with its helper managers."""
        self.inputs = InputManager(input_func)
        self.order_mgr = OrderManager()
        self.display = DisplayManager()
        self.handlers: Dict[str, Callable[[Sequence[str]], None]] = {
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
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _riders() -> List[Rider]:
        return SystemManager.get_riders()

    @staticmethod
    def _orders() -> List[Order]:
        return get_value("orders") or []

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: Sequence[str]) -> None:
        """Create an order, assign a rider and show the route map."""
        coords = self.inputs.parse_coordinates(list(args)) if args \
            else self.inputs.prompt_coordinates()
        order = self.order_mgr.create_order(coords)
        try:
            rider, recruited = self.order_mgr.assign_order(order)
        except RuntimeError as exc:
            raise RuntimeError(str(exc)) from None

        route = build_route_points(rider, order)
        length = PathPlanner.path_length(route)
        eta = math.ceil(length / rider.speed) if rider.speed else 0

        print(f"Restaurant grid position: {order.res_pos}")
        print(f"Customer grid position:   {order.cus_pos}")
        print(f"New rider added: {'yes' if recruited else 'no'}")
        print(f"Assigned rider: #{rider.rider_id} | speed: {rider.speed} units/tick "
              f"| route length: {length} units | estimated time: {eta} tick(s)")
        if rider.load > 1:
            print(f"Note: rider has {rider.load} orders queued; ETA covers this order's leg only.")
        print(self.display.render_map(self._riders(), self._orders(), route))

    def cmd_status(self, args: Sequence[str]) -> None:
        """Show the system snapshot."""
        issues = SystemManager.check_consistency()
        print(self.display.status_text(SystemManager.get_funds(),
                                       SystemManager.current_tick(),
                                       self._riders(), issues))

    def cmd_orders(self, args: Sequence[str]) -> None:
        """Show every order."""
        print(self.display.orders_text(self._orders()))

    def cmd_riders(self, args: Sequence[str]) -> None:
        """Show the status-change log of all riders."""
        print(self.display.riders_text(self._riders()))

    def cmd_map(self, args: Sequence[str]) -> None:
        """Show the ASCII map."""
        print(self.display.render_map(self._riders(), self._orders()))

    def cmd_tick(self, args: Sequence[str]) -> None:
        """Advance the simulation clock."""
        count = self.inputs.parse_tick_count(list(args))
        for _ in range(count):
            if not SystemManager.is_running():
                break
            SystemManager.tick()
        busy = [r for r in self._riders() if r.orders]
        print(f"Advanced {count} tick(s). Current tick: {SystemManager.current_tick()}.")
        for rider in busy:
            print(f"  Rider #{rider.rider_id} at ({rider.x},{rider.y}) "
                  f"{STATE_NAMES.get(rider.state, rider.state)} "
                  f"orders={[o.id for o in rider.orders]}")

    def cmd_save(self, args: Sequence[str]) -> None:
        """Persist the system state to JSON."""
        path = SystemManager.save_state()
        print(f"System state saved to {path}")

    def cmd_history(self, args: Sequence[str]) -> None:
        """Print recent commands."""
        recent = self.inputs.history[-20:]
        if not recent:
            print("No commands entered yet.")
        for index, line in enumerate(recent, 1):
            print(f"  {index:>2}. {line}")

    def cmd_help(self, args: Sequence[str]) -> None:
        """Print the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args: Sequence[str]) -> None:
        """Stop the main loop."""
        SystemManager.stop()
        print("Shutting down...")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def _recover(self) -> None:
        """Check consistency and repair rider states after a failure."""
        issues = SystemManager.check_consistency()
        if issues:
            repaired = SystemManager.repair_state()
            logger.warning("Recovered from %d issue(s); repaired %d rider(s)",
                           len(issues), repaired)

    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        print(BANNER)
        print(HELP_TEXT)
        while SystemManager.is_running():
            try:
                parsed = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if parsed is None:
                continue
            name, args = parsed
            handler = self.handlers.get(name)
            if handler is None:
                print(f"Unknown command '{name}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except RuntimeError as exc:
                print(f"Cannot complete command: {exc}")
            except Exception as exc:  # Error recovery: keep the loop alive.
                logger.exception("Unexpected failure in command '%s'", name)
                print(f"Unexpected error: {exc}. Attempting state recovery.")
                self._recover()
        print("Goodbye.")


def main() -> None:
    """Configure logging, initialise the system and start the CLI."""
    level = getattr(logging, str(config.LOG_LEVEL).upper(), logging.WARNING)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_system()
    try:
        DispatchApp().run()
    except Exception:  # pragma: no cover - last-resort guard
        logger.exception("Fatal error")
        sys.exit(1)


if __name__ == "__main__":
    main()
