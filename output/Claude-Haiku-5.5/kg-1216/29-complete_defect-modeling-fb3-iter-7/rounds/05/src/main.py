"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [config.json]
"""

import logging
import sys
from typing import Dict, List, Optional

from display import DisplayManager
from input_manager import CommandError, InputManager
from order_model import Order
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import DEFAULT_STATE_PATH, SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order: restaurant then customer, each 0-800.
                       Prompts for the four numbers when omitted.
  status (s)           Funds, rider count, and each rider's state and orders.
  orders (o)           All orders with start time, locations, distance, time, rider.
  riders (r)           Status-change log of every rider.
  map (m)              ASCII map with riders, restaurants, customers and routes.
  tick [n] (t)         Advance simulated time by n ticks (default 1).
  save [path]          Save configuration, riders and orders to JSON.
  history              Show command history.
  !! / !n              Repeat the last command / history entry n.
  help (h, ?)          Show this help.
  quit (q, x, exit)    Save state and exit.
"""


class Application:
    """Interactive command loop bound to a SystemManager.

    Attributes:
        system: The simulation being controlled.
        inp: InputManager handling reading and history.
        display: DisplayManager for all output.
        planner: PathPlanner used for route previews.
    """

    MAX_TICKS_PER_COMMAND = 10000

    def __init__(
        self,
        system: SystemManager,
        input_manager: Optional[InputManager] = None,
        display: Optional[DisplayManager] = None,
    ) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            input_manager: Optional InputManager (defaults to stdin).
            display: Optional DisplayManager.
        """
        self.system = system
        self.inp = input_manager or InputManager()
        self.display = display or DisplayManager()
        self.planner = PathPlanner()
        self._commands: Dict[str, object] = {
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
        """Run the main loop until the system stops running."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line()
            except CommandError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except KeyboardInterrupt:
                print("\nInterrupted. Type 'quit' to exit.")
            except Exception as exc:  # error recovery: keep the session alive
                logger.exception("unexpected error while executing '%s'", line)
                print(f"Unexpected error: {exc}. The system state has been preserved.")
        self._auto_save()

    def execute(self, line: str) -> None:
        """Parse and run a single command line.

        Args:
            line: Resolved command line.
        """
        command, args = InputManager.parse(line)
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the command list.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and dispatch it to the best rider."""
        tokens = args
        if not tokens:
            prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
            tokens = self.inp.read_line(prompt).replace(",", " ").split()
        try:
            values = InputManager.parse_coordinates(tokens)
        except ValueError as exc:
            print(f"Input error: {exc}")
            return

        order = Order(values[:2], values[2:])
        rider, recruited = self.system.submit_order(order)
        print(
            f"Order #{order.id}: restaurant {order.raw_restaurant} -> cell centre {order.res_pos}, "
            f"customer {order.raw_customer} -> cell centre {order.cus_pos}"
        )
        print(f"New rider added: {'yes' if recruited else 'no'}")
        if rider is None:
            print("No rider available yet; the order is pending. Advance time with 'tick'.")
            return

        route = self.system.order_manager.route_for(rider, order)
        print(self.display.render_assignment(rider, order, route))
        route_points = [rider.position()] + list(route.waypoints)
        print(self.display.render_map(self.system.riders, [order], extra_routes=[route_points]))

    def cmd_status(self, args: List[str]) -> None:
        """Show the system snapshot and run a consistency check."""
        print(self.display.render_status(self.system))
        issues = self.system.check_consistency()
        if issues:
            print("Consistency check repaired the following:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("Consistency check: OK")

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of all riders."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        print(self.display.render_map(self.system.riders, self.system.order_manager.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = InputManager.parse_int(args[0], "tick count")
            except ValueError as exc:
                print(f"Input error: {exc}")
                return
        if not 1 <= count <= self.MAX_TICKS_PER_COMMAND:
            print(f"Tick count must be between 1 and {self.MAX_TICKS_PER_COMMAND}.")
            return
        for _ in range(count):
            for order in self.system.tick():
                print(
                    f"t={self.system.simulated_time}: order #{order.id} delivered by rider "
                    f"#{order.rider_id} (time {order.time_taken}, distance {order.distance:.1f}, "
                    f"efficiency {order.delivery_record.efficiency:.3f})"
                )
        print(
            f"Simulated time: {self.system.simulated_time} | funds: {self.system.funds} | "
            f"riders: {len(self.system.riders)} | pending orders: {len(self.system.pending_orders)}"
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            saved = self.system.save_state(path)
            print(f"State saved to {saved}")
        except OSError as exc:
            print(f"Could not save state: {exc}")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        lines = self.inp.history_lines()
        print("\n".join(lines) if lines else "No commands yet.")

    def cmd_help(self, args: List[str]) -> None:
        """Show the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop after saving state."""
        self.system.running = False
        print("Exiting. Saving state...")

    def _auto_save(self) -> None:
        """Save state on exit, reporting failures without raising."""
        try:
            self.system.save_state(DEFAULT_STATE_PATH)
        except OSError as exc:
            logger.warning("automatic save failed: %s", exc)
            print(f"Warning: automatic save failed: {exc}")


def configure_logging() -> None:
    """Send log output to ``dispatch.log`` in the working directory."""
    handlers: List[logging.Handler] = []
    try:
        handlers.append(logging.FileHandler("dispatch.log", encoding="utf-8"))
    except OSError:
        handlers.append(logging.NullHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Start the simulator.

    Args:
        argv: Optional argument list; the first item may be a config file path.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = args[0] if args else "dispatch_config.json"
    configure_logging()
    try:
        sim = init_system(config_path)
    except Exception as exc:  # fatal start-up error
        logger.exception("initialisation failed")
        print(f"Fatal error during start-up: {exc}")
        return 1
    print(f"System ready. Funds: {sim.funds}, riders: {len(sim.riders)}.")
    Application(sim).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
