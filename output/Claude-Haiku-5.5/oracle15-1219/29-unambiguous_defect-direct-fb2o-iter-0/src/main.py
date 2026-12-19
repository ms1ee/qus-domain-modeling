"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Each iteration of the main loop represents one simulated tick: the user
enters a command, it is executed, and then the simulation advances by one
tick (riders move, pending orders are retried, costs are charged). The
``tick N`` command advances N additional ticks.

Run with: ``python src/main.py``
"""

import logging
import os
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

LOG_FILE = os.path.join(os.getcwd(), "dispatch.log")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order (restaurant + customer, 0-800).
                            Prompts for coordinates if omitted.
  status               (st) Funds, riders and their states.
  orders               (o)  All orders with timing and assignments.
  riders               (r)  Status-change history of every rider.
  map                  (m)  Show the ASCII map.
  tick [n]             (t)  Advance the simulation by n extra ticks.
  save                      Save state to dispatch_state.json.
  history              (h)  Show recent commands.
  help                 (?)  Show this help.
  quit | exit          (q)  Leave the program.
  !!                        Repeat the previous command.
Each command is followed by one simulated tick."""


def setup_logging() -> None:
    """Configure logging to ``dispatch.log`` (falls back to a null handler)."""
    try:
        handler: logging.Handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    except OSError:
        handler = logging.NullHandler()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
    )


class DispatchApp:
    """Wire the managers together and run the interactive command loop."""

    def __init__(self, out: Callable[[str], None] = print):
        """Initialise the system and all managers.

        Args:
            out: Function used to print output (injectable for testing).
        """
        self.out = out
        self.system: SystemManager = init_system()
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager(output_func=out)
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until the user quits."""
        self.out("Food Delivery Order Dispatch Simulator. Type 'help' for commands.")
        self.out(f"Initial funds: {self.system.funds}")
        while globalvar.get_value("running", True):
            try:
                raw = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            except InputError as exc:
                self.out(f"Input error: {exc}")
                continue

            try:
                keep_running = self.execute(raw)
            except InputError as exc:
                self.out(f"Input error: {exc}")
                keep_running = True
            except Exception:  # pylint: disable=broad-except
                logger.exception("Unexpected error while executing %r", raw)
                self.out("An unexpected error occurred; the system state was checked and recovered.")
                self.recover()
                keep_running = True

            if not keep_running:
                globalvar.set_value("running", False)
                break
            self.advance(1)
        self.out("Goodbye.")

    def execute(self, raw: str) -> bool:
        """Execute one raw command line.

        Returns:
            False if the program should exit, True otherwise.
        """
        command, args = self.inp.parse_command(raw)
        if not command:
            return True
        if command in ("quit", "exit"):
            return False
        handler = self._handlers[command]
        handler(args)
        return True

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def advance(self, ticks: int) -> None:
        """Advance the simulation by ``ticks`` units of time."""
        for _ in range(ticks):
            tick = int(globalvar.get_value("tick", 0)) + 1
            globalvar.set_value("tick", tick)
            for rider in list(self.system.riders()):
                try:
                    rider.move()
                except Exception:  # pylint: disable=broad-except
                    logger.exception("Rider %s failed to move; continuing", rider.rider_id)
            self.orders.dispatch_pending()
            self.system.charge_operating_costs()
            if tick % 100 == 0:
                self.recover()

    def recover(self) -> None:
        """Check and repair system state, logging every action taken."""
        for action in self.system.recover():
            self.out(f"[recovery] {action}")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and show the route map."""
        if args:
            coords: Optional[List[int]] = self.inp.parse_coordinates(args)
        else:
            self.out("Enter restaurant_x restaurant_y customer_x customer_y (0-800), or 'cancel':")
            coords = self.inp.prompt_coordinates()
        if coords is None:
            self.out("Order entry cancelled.")
            return

        order = self.orders.create_order(coords)
        rider, new_added = self.orders.dispatch(order)
        self.out(f"Restaurant grid position: {order.res_pos}")
        self.out(f"Customer grid position: {order.cus_pos}")
        self.out(f"New rider added: {'yes' if new_added else 'no'}")
        if rider is None:
            self.out(f"Order #{order.id} is pending: no rider available "
                     f"(funds: {self.system.funds}).")
            return

        route = self.orders.estimate_route(rider, order)
        eta = self.orders.estimate_eta(rider, route)
        self.out(f"Order #{order.id} assigned to rider #{rider.rider_id} "
                 f"(speed {rider.speed} units/tick).")
        self.out(f"Estimated time to deliver: {eta} tick(s) "
                 f"(estimate from the rider's current position).")
        self.out(self.display.render_map(highlight_route=route))

    def cmd_status(self, _args: List[str]) -> None:
        """Show the system snapshot."""
        self.out(self.display.status_report())

    def cmd_orders(self, _args: List[str]) -> None:
        """Show all orders."""
        self.out(self.display.orders_report())

    def cmd_riders(self, _args: List[str]) -> None:
        """Show the status-change history of every rider."""
        self.out(self.display.riders_report())

    def cmd_map(self, _args: List[str]) -> None:
        """Show the ASCII map."""
        self.out(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by an additional number of ticks."""
        count = self.inp.parse_count(args, default=1)
        self.advance(count)
        self.out(f"Advanced {count} tick(s); now at tick {globalvar.get_value('tick', 0)}.")

    def cmd_save(self, _args: List[str]) -> None:
        """Persist the system state to JSON."""
        path = self.system.save_state()
        self.out(f"State saved to {path}")

    def cmd_history(self, _args: List[str]) -> None:
        """Show the most recent commands entered in this session."""
        recent = self.inp.history[-20:]
        if not recent:
            self.out("No command history yet.")
            return
        start_index = len(self.inp.history) - len(recent) + 1
        for offset, item in enumerate(recent):
            self.out(f"{start_index + offset:>4}  {item}")

    def cmd_help(self, _args: List[str]) -> None:
        """Show the command help."""
        self.out(HELP_TEXT)


def main() -> None:
    """Program entry point."""
    setup_logging()
    app = DispatchApp()
    app.run()


if __name__ == "__main__":
    sys.exit(main())
