"""Interactive command-line application.

Command loop semantics: each loop iteration represents one simulation tick.
After every command line the simulation advances by one tick, except for
commands that do not consume simulated time (help, history, save, quit) and
``tick N``, which advances exactly N ticks.
"""

import logging
import math
from typing import Dict, List, Optional, Sequence

from display import DisplayManager
from grid import CELL_SIZE, Point, cell_of, is_intersection, manhattan
from input_manager import InputError, InputManager
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.app")

DEFAULT_STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Shows assigned rider, route map, speed and ETA.
  status (s)           Funds, tick, every rider's location, state and orders.
  orders (o)           Details of all orders (time, distance, rider, status).
  riders (r)           Full status-change log for every rider.
  map (m)              ASCII map with riders and active orders.
  tick [n] (t)         Advance the simulation by n ticks (default 1).
  save [file]          Save state as JSON (default dispatch_state.json).
  history (h)          Show recent command history.
  help (?)             Show this help.
  quit (q, exit)       Exit the program.
Shortcuts: '!!' repeats the previous command. Each other command advances
the simulation by one tick."""


class DispatchApp:
    """Ties the system manager to the command-line interface."""

    def __init__(self, system, input_manager: Optional[InputManager] = None,
                 display: Optional[DisplayManager] = None,
                 planner: Optional[PathPlanner] = None) -> None:
        """Create the application.

        Args:
            system: Configured :class:`system.SystemManager`.
            input_manager: Optional input handler (created when omitted).
            display: Optional display manager (created when omitted).
            planner: Optional path planner (created when omitted).
        """
        self.system = system
        self.orders = system.order_manager
        self.input = input_manager or InputManager()
        self.display = display or DisplayManager()
        self.planner = planner or PathPlanner()
        self._handlers: Dict[str, callable] = {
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
        }

    def run(self) -> None:
        """Run the main loop until the user quits or input ends."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.input.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                advance = self.execute(line)
            except Exception:  # noqa: BLE001 - keep the loop alive
                logger.exception("Unexpected failure while handling command")
                print("Unexpected error; system state preserved. "
                      "See log for details.")
                advance = False
            if advance and self.system.running:
                self.system.advance(1)
        print("Goodbye.")

    def execute(self, line: str) -> bool:
        """Execute one command line.

        Args:
            line: Raw input line.

        Returns:
            True if the command consumes one tick of simulated time.
        """
        if not line:
            return False
        try:
            resolved = self.input.resolve_shortcut(line)
            command, args = self.input.parse_command(resolved)
        except InputError as exc:
            print(f"Input error: {exc}")
            return False
        if not command:
            return False
        return self._handlers[command](args)

    # ----- helpers -------------------------------------------------------

    def _estimate_route(self, rider, order) -> List[Point]:
        """Estimate the route from a rider's current end point to the order.

        Riders in mid-street start the estimate from the end of their
        current leg, or from the nearest street endpoint when idle.
        """
        origin = rider.position
        if not is_intersection(*origin):
            if rider.path:
                origin = rider.path[-1]
            else:
                origin = (origin[0] // CELL_SIZE * CELL_SIZE
                          if origin[0] % CELL_SIZE else origin[0],
                          origin[1] // CELL_SIZE * CELL_SIZE
                          if origin[1] % CELL_SIZE else origin[1])
        first = self.planner.plan(origin, order.restaurant_node)
        second = self.planner.plan(order.restaurant_node, order.customer_node)
        return first + second[1:]

    # ----- command handlers ----------------------------------------------

    def _cmd_start(self, args: List[str]) -> bool:
        """Create an order, dispatch it and display the assignment."""
        if not args:
            args = self.input.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.input.parse_coordinates(args)
        order = self.orders.create_order((coords[0], coords[1]),
                                         (coords[2], coords[3]))
        try:
            rider, new_rider = self.system.dispatch_order(order)
        except RuntimeError as exc:
            self.orders.reject(order, str(exc))
            print(f"Order #{order.id} rejected: {exc}")
            return True

        rc = cell_of(order.restaurant)
        cc = cell_of(order.customer)
        print(f"Order #{order.id} accepted.")
        print(f"  Restaurant: grid cell {rc} center {order.restaurant}")
        print(f"  Customer:   grid cell {cc} center {order.customer}")
        if new_rider:
            print(f"  New rider #{rider.rider_id} recruited. "
                  f"System funds: {self.system.funds}")
        else:
            print(f"  Assigned to existing rider #{rider.rider_id}.")
        route = self._estimate_route(rider, order)
        distance = sum(manhattan(a, b) for a, b in zip(route, route[1:]))
        eta = math.ceil(distance / rider.speed) if distance else 0
        print(f"  Rider speed: {rider.speed} units/tick, route distance: "
              f"{distance} units, estimated time: {eta} ticks")
        print(self.display.render_map(riders=[rider], orders=[order],
                                      routes=[route]))
        return True

    def _cmd_status(self, args: Sequence[str]) -> bool:
        """Print the system status snapshot."""
        print(self.display.render_status(self.system.funds, self.system.tick,
                                         self.system.riders))
        return True

    def _cmd_orders(self, args: Sequence[str]) -> bool:
        """Print details for all orders."""
        print(self.display.render_orders(self.orders.all_orders()))
        average = self.orders.average_efficiency()
        if average is not None:
            print(f"Average delivery efficiency: {average:.2f} units/tick")
        return True

    def _cmd_riders(self, args: Sequence[str]) -> bool:
        """Print the status-change log of every rider."""
        print(self.display.render_rider_log(self.system.riders))
        return True

    def _cmd_map(self, args: Sequence[str]) -> bool:
        """Print the ASCII map with riders and active orders."""
        print(self.display.render_map(riders=self.system.riders,
                                      orders=self.orders.active_orders()))
        return True

    def _cmd_tick(self, args: Sequence[str]) -> bool:
        """Advance the simulation by N ticks (handled here, no auto tick)."""
        count = self.input.parse_tick_count(list(args))
        self.system.advance(count)
        print(f"Advanced {count} tick(s). Current tick: {self.system.tick}")
        return False

    def _cmd_save(self, args: Sequence[str]) -> bool:
        """Persist the system state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_FILE
        saved = self.system.save_state(path)
        print(f"State saved to {saved}")
        return False

    def _cmd_history(self, args: Sequence[str]) -> bool:
        """Print recent command history."""
        entries = self.input.history
        if not entries:
            print("No command history yet.")
        for number, entry in enumerate(entries, start=1):
            print(f"  {number:>3}  {entry}")
        return False

    def _cmd_help(self, args: Sequence[str]) -> bool:
        """Print the command reference."""
        print(HELP_TEXT)
        return False

    def _cmd_quit(self, args: Sequence[str]) -> bool:
        """Stop the main loop."""
        self.system.shutdown()
        return False


__all__ = ["DispatchApp", "HELP_TEXT", "DEFAULT_STATE_FILE"]
