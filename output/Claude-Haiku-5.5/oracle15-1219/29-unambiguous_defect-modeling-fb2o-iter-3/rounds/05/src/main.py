"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys
from typing import Callable, Dict, List, Optional

import config
import globalvar
import persistence
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager, planned_route
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Type 'help' for commands. Coordinates are 0-800; streets run every 100 units."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  create an order: restaurant then customer coordinates
  status               (t)  system funds, tick, riders and their orders
  orders               (o)  details of all orders
  riders               (r)  event log of every rider (status changes)
  map                  (m)  ASCII map of riders and active orders
  tick [n]             (k)  advance the simulation by n ticks (default 1)
  run                  (u)  advance until every active order is delivered
  save [file]          (v)  save a JSON snapshot (default state.json)
  history              (h)  list entered commands
  help                 (?)  show this help
  quit | exit          (q)  leave the program
  !!                        repeat the previous command"""


class DispatchApp:
    """Interactive application that maps commands onto the simulator."""

    def __init__(
        self,
        inputs: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
        out: Callable[[str], None] = print,
    ) -> None:
        """Create the application and wire the managers together.

        Args:
            inputs: Command reader; defaults to the standard input.
            display: Output renderer.
            out: Function used to print output lines.
        """
        self.system = SystemManager()
        self.orders = OrderManager(self.system)
        self.inputs = inputs if inputs is not None else InputManager()
        self.display = display if display is not None else DisplayManager()
        self.out = out
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self) -> int:
        """Run the main command loop until the user quits.

        Returns:
            Process exit code (0 on normal termination).
        """
        self.out(WELCOME)
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            if not line:
                continue
            try:
                name, args = self.inputs.resolve(line)
            except ValueError as exc:
                self.out(f"Error: {exc}")
                continue
            try:
                self.handlers[name](args)
            except (ValueError, RuntimeError, LookupError) as exc:
                self.out(f"Error: {exc}")
            except Exception:  # keep the session alive on unexpected faults
                logger.exception("Unexpected error while running '%s'", name)
                self.out("Unexpected internal error; the system state has been preserved.")
        self.out("Goodbye.")
        return 0

    def _all_orders(self) -> List:
        """Return all orders from the global store."""
        return list(globalvar.get_value("orders", []))

    def _has_active_work(self) -> bool:
        """Return True while any rider still carries an order."""
        return any(rider.orders for rider in self.system.riders)

    def _advance_one(self) -> int:
        """Run one simulation tick and return the number of orders completed in it."""
        tick = self.system.advance_tick()
        return sum(1 for o in self._all_orders() if o.completion_time == tick)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and show the assigned route."""
        coords = self.inputs.read_order_coordinates(args)
        order = self.orders.create_order((coords[0], coords[1]), (coords[2], coords[3]))
        rider, added = self.orders.assign_order(order)
        route = planned_route(rider, order)
        self.out(self.display.format_assignment(order, rider, added))
        self.out(self.display.render_map(riders=[rider], orders=[order], route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, clock, and each rider's state and orders."""
        self.out(
            self.display.format_status(self.system.funds, self.system.current_tick, self.system.riders)
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show the table of all orders."""
        self.out(self.display.format_orders(self._all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded rider status change."""
        self.out(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in self._all_orders() if o.status not in ("completed", "rejected")]
        self.out(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_tick_count(args)
        completed = 0
        for _ in range(count):
            completed += self._advance_one()
        self.out(
            f"Advanced {count} tick(s). Current tick: {self.system.current_tick}. "
            f"Orders completed: {completed}."
        )

    def cmd_run(self, args: List[str]) -> None:
        """Advance until all active orders are delivered (bounded by MAX_RUN_TICKS)."""
        ticks = 0
        completed = 0
        while self._has_active_work() and ticks < config.MAX_RUN_TICKS:
            completed += self._advance_one()
            ticks += 1
        if self._has_active_work():
            self.out(f"Stopped after {ticks} ticks; some orders are still in progress.")
        self.out(
            f"Ran {ticks} tick(s). Current tick: {self.system.current_tick}. "
            f"Orders completed: {completed}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save a JSON snapshot of the simulation."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        persistence.save_state(path, self.system, self._all_orders())
        self.out(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """List previously entered commands."""
        history = self.inputs.command_history
        if not history:
            self.out("No commands entered yet.")
            return
        for index, entry in enumerate(history, start=1):
            self.out(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main() -> int:
    """Load settings, initialise the system and start the command loop.

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = persistence.load_settings(config.DEFAULT_SETTINGS_FILE)
    persistence.apply_settings(settings)
    init_system()
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
