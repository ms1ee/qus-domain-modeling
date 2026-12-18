"""Command-line entry point for the food delivery dispatch simulator.

Each loop iteration reads one command, executes it, and then advances the
simulation by one tick (riders move, pending orders are dispatched and
completed orders are settled).
"""

import logging
import sys
from typing import Callable, Dict, List, Optional

import globalvar
from config import load_config
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

LOGGER = logging.getLogger("dispatch.main")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)
  status  (s)          Funds, riders and their states
  orders  (o)          Details of all orders
  riders  (r)          Event log of every rider
  map     (m)          ASCII map of riders and active orders
  save [file]          Save the system state as JSON
  history (hist)       Show command history
  !! / !n              Repeat last command / command number n
  help    (h, ?)       Show this help
  quit (q) / exit (e)  Leave the program
Each command advances the simulation by one tick."""


def setup_logging(log_file: str) -> None:
    """Configure file logging, falling back to warnings on stderr."""
    try:
        logging.basicConfig(
            filename=log_file,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.WARNING)


class DispatchApp:
    """Wires together the managers and runs the command loop."""

    def __init__(
        self,
        config: Optional[Dict] = None,
        input_func: Optional[Callable[[str], str]] = None,
        output_func: Optional[Callable[..., None]] = None,
    ) -> None:
        """Initialise the system and all helper managers."""
        self.config = config or load_config()
        self.system: SystemManager = init_system(self.config)
        self.planner = PathPlanner(self.config["map_size"], self.config["cell_size"])
        self.orders = OrderManager()
        self.display = DisplayManager(self.config["map_size"], self.config["cell_size"])
        self.inputs = InputManager(input_func)
        self.out = output_func or print
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        globalvar.set_value("tick", globalvar.get_value("tick", 0) + 1)
        for rider in list(self.system.riders):
            rider.move()
        self.orders.assign_pending()
        self.system.settle_completed_orders()
        self.system.check_consistency()

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order from user coordinates and dispatch it."""
        if args:
            coords = InputManager.parse_coordinates(" ".join(args))
        else:
            coords = self.inputs.read_order_coordinates()
        rx, ry, cx, cy = coords
        order = self.orders.create_order((rx, ry), (cx, cy))
        self.system.add_funds(self.config["order_fee"])
        new_rider = self.system.try_recruit()
        rider = self.orders.submit(order)

        route_map = ""
        eta = 0
        if rider is not None:
            route = self.planner.plan_route(
                (rider.x, rider.y), [order.res_center, order.cus_center]
            )
            eta = self.display.estimate_ticks(
                PathPlanner.route_length((rider.x, rider.y), route), rider.speed
            )
            route_map = self.display.render_map(
                riders=[rider],
                orders=[order],
                route=[(rider.x, rider.y)] + route,
            )
        else:
            route_map = self.display.render_map(orders=[order])
        self.out(self.display.format_assignment(order, rider, new_rider, route_map, eta))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot."""
        self.out(
            self.display.format_status(
                globalvar.get_value("tick", 0),
                self.system.funds,
                self.system.riders,
                len(self.orders.pending_orders()),
            )
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Print details of all orders."""
        self.out(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log of all riders."""
        self.out(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self.out(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.orders.active_orders(),
            )
        )

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file."""
        path = self.system.save_state(args[0] if args else None)
        self.out(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        history = self.inputs.history
        if not history:
            self.out("History is empty.")
            return
        for index, entry in enumerate(history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                line = self.inputs.read_command()
            except EOFError:
                break
            except KeyboardInterrupt:
                self.out("")
                break
            except ValueError as exc:
                self.out(f"Input error: {exc}")
                continue

            name, args = self.inputs.parse_command(line)
            if not name:
                self.tick()
                continue
            handler = self.handlers.get(name)
            if handler is None:
                self.out(f"Unknown command '{name}'. Type 'help' for commands.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                self.out(f"Input error: {exc}")
                continue
            except Exception as exc:  # error recovery: keep the system alive
                LOGGER.exception("Command '%s' failed", line)
                self.out(f"Internal error (recovered): {exc}")
                self.system.check_consistency()
                continue
            if self.system.is_running():
                try:
                    self.tick()
                except Exception as exc:
                    LOGGER.exception("Tick failed")
                    self.out(f"Simulation error (recovered): {exc}")
                    self.system.check_consistency()
        LOGGER.info("Dispatch simulator stopped")


def main() -> int:
    """Program entry point."""
    config = load_config()
    setup_logging(config["log_file"])
    app = DispatchApp(config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
