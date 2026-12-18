"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--debug] [--state dispatch_state.json]
"""

import argparse
import logging
import sys
from typing import Callable, List, Optional

import globalvar
from config import (
    DEFAULT_STATE_FILE,
    MAP_SIZE,
    MAX_SIM_TICKS,
    ORDER_COMPLETED,
    ORDER_PENDING,
)
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] (s)  Create an order (restaurant then customer, 0-800) and run it
  status              (t)  System funds, riders, states and assigned orders
  orders              (o)  All orders with times, distance and rider
  riders              (r)  Status-change log of every rider
  map                 (m)  ASCII map of riders and active orders
  tick [n]            (n)  Advance the simulation by n ticks (default 1)
  save [file]         (w)  Save state to JSON
  load [file]         (l)  Load state from JSON
  history             (y)  Show command history
  help                (h)  Show this help
  quit / exit         (q)  Leave the program
  !! / !<n>                Repeat the last command / history item n
"""


class Application:
    """Interactive command loop tying together all managers.

    Attributes:
        system: SystemManager instance.
        orders: OrderManager instance.
        display: DisplayManager instance.
        inputs: InputManager instance.
    """

    def __init__(self, state_file: str = DEFAULT_STATE_FILE,
                 read: Callable[[str], str] = input,
                 write: Callable[[str], None] = print) -> None:
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.state_file = state_file
        self.read = read
        self.write = write
        self.handlers = {
            "start": self.handle_start,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "tick": self.handle_tick,
            "save": self.handle_save,
            "load": self.handle_load,
            "history": self.handle_history,
            "help": self.handle_help,
            "quit": self.handle_quit,
            "exit": self.handle_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the command loop until quit, EOF or interrupt."""
        self.write("Food Delivery Dispatch Simulator")
        self.write(HELP_TEXT)
        while self.system.is_running():
            try:
                line = self.read("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.write("\nExiting.")
                break
            try:
                command, args = self.inputs.parse_line(line)
            except InputError as exc:
                self.write(f"Error: {exc}")
                continue
            if command is None:
                continue
            try:
                self.handlers[command](args)
            except Exception:  # recovery: never crash the interactive loop
                logger.exception("Unexpected error while running '%s'", command)
                self.write("An unexpected error occurred; checking system state.")
                issues = self.system.check_consistency(repair=True)
                if issues:
                    self.write(f"Repaired {len(issues)} inconsistency(ies).")

    # ------------------------------------------------------------------
    # Simulation helpers
    # ------------------------------------------------------------------
    def _maybe_recruit_and_assign(self, order) -> Optional[bool]:
        """Recruit if needed, then assign all pending orders.

        Args:
            order: The order that was just created.

        Returns:
            bool | None: True if a rider was recruited, else False.
        """
        pending = len(self.orders.pending_orders())
        recruited = self.system.try_recruit(pending) is not None
        self.orders.retry_pending()
        return recruited

    def _simulate_until_completed(self, order):
        """Advance the clock until the given order is delivered.

        Args:
            order: Order to be completed.

        Returns:
            tuple: ``(route, ticks)`` where route is the rider's position history.
        """
        rider = self.system.get_rider(order.rider_id)
        route = [rider.position] if rider else []
        ticks = 0
        while order.status != ORDER_COMPLETED and ticks < MAX_SIM_TICKS:
            self.system.tick()
            ticks += 1
            if rider is not None:
                route.append(rider.position)
        return route, ticks

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def handle_start(self, args: List[str]) -> None:
        """Create an order from coordinates and simulate its delivery.

        Args:
            args: Optional four coordinate tokens; prompts otherwise.
        """
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates(self.read, self.write)
            if coords is None:
                self.write("Order cancelled.")
                return
        res_pos = (coords[0], coords[1])
        cus_pos = (coords[2], coords[3])

        order = self.orders.create_order(res_pos, cus_pos)
        recruited = self._maybe_recruit_and_assign(order)

        if order.status == ORDER_PENDING:
            self.write(f"No rider can take order #{order.id} yet (funds: {self.system.funds}). "
                       "It stays pending.")
            return

        rider = self.system.get_rider(order.rider_id)
        self.write("")
        self.write(f"Order #{order.id} accepted.")
        self.write(f"  Restaurant grid point : {order.res_pos}")
        self.write(f"  Customer grid point   : {order.cus_pos}")
        if recruited:
            self.write(f"  New rider added       : yes (rider #{rider.rider_id}, cost 300)")
        else:
            self.write("  New rider added       : no")
        self.write(f"  Assigned rider        : #{rider.rider_id}")
        self.write(f"  Rider speed           : {rider.speed} units/tick")
        self.write("Simulating delivery...")

        route, ticks = self._simulate_until_completed(order)
        if order.status != ORDER_COMPLETED:
            self.write(f"Warning: order #{order.id} not completed after {MAX_SIM_TICKS} ticks.")
            return
        self.write(f"  Delivery time         : {ticks} tick(s)")
        self.write(f"  Route distance        : {order.distance:.1f} units (direct)")
        self.write("Route map (rider path, '*'):")
        self.write(self.display.render_map(riders=[], orders=[order], route=route))

    def handle_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        self.write(self.display.format_status(self.system.snapshot()))

    def handle_orders(self, args: List[str]) -> None:
        """Print every order with timing and assignment details."""
        self.write(self.display.format_orders(self.orders.all_orders()))

    def handle_riders(self, args: List[str]) -> None:
        """Print the status-change log of all riders."""
        self.write(self.display.format_rider_log(self.system.riders))

    def handle_map(self, args: List[str]) -> None:
        """Print the map with riders and active orders."""
        active = [o for o in self.orders.all_orders() if o.status != ORDER_COMPLETED]
        self.write(self.display.render_map(riders=self.system.riders, orders=active))

    def handle_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks (1-1000).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.write("Error: tick count must be an integer.")
                return
            if not 1 <= count <= 1000:
                self.write("Error: tick count must be between 1 and 1000.")
                return
        for _ in range(count):
            self.system.tick()
        self.write(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")

    def handle_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else self.state_file
        try:
            self.system.save_state(path)
            self.write(f"State saved to {path}.")
        except OSError as exc:
            self.write(f"Error: could not save state: {exc}")

    def handle_load(self, args: List[str]) -> None:
        """Load the system state from a JSON file."""
        path = args[0] if args else self.state_file
        try:
            self.system.load_state(path)
            self.write(f"State loaded from {path}.")
        except OSError as exc:
            self.write(f"Error: could not read state: {exc}")
        except (ValueError, KeyError, TypeError) as exc:
            self.write(f"Error: invalid state file: {exc}")

    def handle_history(self, args: List[str]) -> None:
        """Print the command history with item numbers."""
        if not self.inputs.history:
            self.write("No commands in history.")
            return
        for index, item in enumerate(self.inputs.history, start=1):
            self.write(f"  {index:>3}  {item}")

    def handle_help(self, args: List[str]) -> None:
        """Print the command help."""
        self.write(HELP_TEXT)

    def handle_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.write("Goodbye.")


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    parser.add_argument("--state", default=DEFAULT_STATE_FILE,
                        help="default JSON state file for save/load")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    try:
        import readline  # noqa: F401  (enables arrow-key history on supported systems)
    except ImportError:
        pass

    init_system()
    app = Application(state_file=args.state)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
