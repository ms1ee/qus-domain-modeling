"""Command-line entry point for the food delivery dispatch simulator."""

from __future__ import annotations

import logging
import sys
from typing import Any, Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner, point_to_cell
from system import SystemManager, init_system

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

WELCOME = (
    "Food Delivery Dispatch Simulator\n"
    "Each command advances the simulation by one tick. Type 'help' for "
    "commands."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [a/1] Create an order (restaurant then customer, 0-800)
  status               [st/2] System funds, riders and their orders
  orders               [o/3]  All orders with timings and riders
  riders               [r/4]  Status change log of every rider
  map                  [m/5]  ASCII map of riders and active orders
  save [file]          [6]    Save state to JSON (default dispatch_state.json)
  help                 [h/?]  Show this help
  quit                 [q]    Exit (also: exit)"""

logger = logging.getLogger(__name__)


class DispatchApp:
    """Ties the command interface to the system, orders and display."""

    def __init__(self, config_path: Optional[str] = CONFIG_FILE,
                 input_manager: Optional[InputManager] = None,
                 output: Callable[..., None] = print) -> None:
        """Initialise the system and the interface components.

        Args:
            config_path: Optional JSON configuration file.
            input_manager: Input handler; a default is created when None.
            output: Function used to print text.
        """
        self.system: SystemManager = init_system(config_path)
        self.input = input_manager or InputManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self._print = output
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "help": self.cmd_help,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop; each iteration is one simulated tick."""
        self._print(WELCOME)
        while self.system.running:
            line = self.input.read_command()
            if line is None:
                self._print("\nInput closed, exiting.")
                break
            name, args = self.input.parse_command(line) if line else ("wait", [])
            if name == "quit":
                self.system.stop()
                break
            if name is None:
                self._print(f"Unknown command '{line}'. Type 'help'.")
                continue
            if name != "wait":
                self._dispatch(name, args)
            self._tick()

    def _dispatch(self, name: str, args: List[str]) -> None:
        """Run a command handler, isolating unexpected failures."""
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Command '{name}' is not implemented.")
            return
        try:
            handler(args)
        except Exception as exc:
            logger.exception("command %s failed", name)
            self._print(f"Error while running '{name}': {exc}")

    def _tick(self) -> None:
        """Advance the simulation and print the events that happened."""
        try:
            events = self.system.tick()
        except Exception as exc:
            logger.exception("tick failed")
            self._print(f"Simulation error (state recovered): {exc}")
            self.system.repair()
            return
        for event in events:
            self._print(f"  * {event}")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign a rider and show the planned route.

        Args:
            args: Optional four coordinates; prompted for when omitted.
        """
        if args:
            try:
                coords = self.input.parse_coordinates(args)
            except InputError as exc:
                self._print(f"Invalid input: {exc}")
                return
        else:
            coords = self.input.prompt_coordinates()
            if coords is None:
                self._print("Order cancelled.")
                return
        rx, ry, cx, cy = coords
        order = self.system.orders.create_order((rx, ry), (cx, cy))
        new_riders = self.system.check_recruitment()
        rider = self.system.orders.assign(order)

        self._print(f"Order #{order.id} created at tick {order.start_time}.")
        self._print(f"  Restaurant: input ({rx},{ry}) -> cell "
                    f"{point_to_cell(order.res_pos)} centre {order.res_pos}")
        self._print(f"  Customer:   input ({cx},{cy}) -> cell "
                    f"{point_to_cell(order.cus_pos)} centre {order.cus_pos}")
        if new_riders:
            ids = ", ".join(f"R{r.rider_id}" for r in new_riders)
            self._print(f"  New rider added: yes ({ids})")
        else:
            self._print("  New rider added: no")
        if rider is None:
            self._print("  No rider available; the order is pending.")
            return

        stops: List[Any] = []
        for queued in rider.orders:
            stops.extend([queued.res_pos, queued.cus_pos])
            if queued is order:
                break
        waypoints = self.planner.plan_route(rider.position, stops)
        ticks = self.planner.estimate_ticks(rider.position, waypoints,
                                            rider.speed)
        cells = self.planner.route_cells(rider.position, waypoints)
        self._print(f"  Assigned to rider R{rider.rider_id} "
                    f"(speed {rider.speed} units/tick, "
                    f"state {rider.state_name})")
        if len(rider.orders) > 1:
            self._print(f"  Queued behind {len(rider.orders) - 1} order(s).")
        self._print(f"  Estimated time to customer: {ticks} tick(s)")
        self._print(self.display.render_map(
            riders=[rider], orders=[order], route_cells=cells))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, riders, their state and order lists."""
        text = self.display.render_status(
            funds=self.system.funds,
            sim_time=self.system.sim_time,
            riders=self.system.riders,
            pending_count=len(self.system.orders.pending_orders),
            issues=self.system.check_consistency(),
        )
        self._print(text)

    def cmd_orders(self, args: List[str]) -> None:
        """Show details for all orders."""
        orders = globalvar.get_value("orders", []) or []
        self._print(self.display.render_orders(orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status change log for every rider."""
        self._print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        orders = [o for o in globalvar.get_value("orders", []) or []
                  if o.status != "completed"]
        self._print(self.display.render_map(riders=self.system.riders,
                                            orders=orders))

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file.

        Args:
            args: Optional destination file path.
        """
        path = args[0] if args else STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            self._print(f"Could not save state: {exc}")
            return
        self._print(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text."""
        self._print(HELP_TEXT)


def configure_logging(path: str = LOG_FILE) -> None:
    """Send diagnostic logs to a file so the interactive output stays clean.

    Args:
        path: Log file path.
    """
    try:
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.CRITICAL)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (unused; reserved for future options).

    Returns:
        Process exit code.
    """
    configure_logging()
    try:
        app = DispatchApp()
        app.run()
    except KeyboardInterrupt:
        print("\nInterrupted, exiting.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
