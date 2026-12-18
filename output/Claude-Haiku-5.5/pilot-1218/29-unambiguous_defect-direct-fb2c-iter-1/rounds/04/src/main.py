"""Command-line entry point for the food delivery dispatch simulator.

The main loop reads commands; simulated time advances one tick per
``step`` iteration, with every rider moving once per tick.
"""

import logging
import sys
from typing import Callable, List, Optional

import config
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager, estimate_ticks
from path_planner import PathPlanner
from storage import save_state
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcuts in parentheses):
  start (s) x1 y1 x2 y2   Create an order: restaurant (x1,y1), customer (x2,y2), 0-800
                          Prompts for the four numbers if they are not given.
  status (st)             Show system funds and every rider's state and orders
  orders (o)              Show all orders with timing and assignment details
  riders (r)              Show every rider status-change record
  map (m)                 Show the ASCII street map with riders and orders
  step (t) [n]            Advance simulated time by n ticks (default 1)
  save [file]             Save state to JSON (default {data})
  help (h, ?)             Show this help
  quit (q, exit)          Exit the program""".format(data=config.DATA_FILE)


class DispatchApp:
    """Interactive application that wires managers together and runs commands."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output_func: Callable[[str], None] = print) -> None:
        """Create the application and initialise the simulation state.

        Args:
            input_func: Function used to read a line of input.
            output_func: Function used to print output.
        """
        init_system()
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.planner = PathPlanner()
        self.inputs = InputManager()
        self.read = input_func
        self.out = output_func
        self._setup_history()

    @staticmethod
    def _setup_history() -> None:
        """Enable line editing and command history when readline is available."""
        try:
            import readline  # noqa: F401  (side effect: enables history keys)
        except ImportError:
            logger.debug("readline unavailable; history disabled")

    # ------------------------------------------------------------ main loop
    def run(self) -> int:
        """Run the command loop until the user quits.

        Returns:
            Process exit code (0 on normal termination).
        """
        self.out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.read("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            if not line or not line.strip():
                continue
            try:
                self.execute(line)
            except InputError as exc:
                self.out(f"Error: {exc}")
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("unexpected error while executing '%s'", line)
                self.out("An unexpected internal error occurred; checking system state.")
                self._recover()
        return 0

    def execute(self, line: str) -> None:
        """Parse and execute one command line.

        Args:
            line: Raw command text.
        """
        command, args = self.inputs.parse_line(line)
        handler = getattr(self, f"cmd_{command}")
        handler(args)

    def _recover(self) -> None:
        """Run consistency checks and report any issues found."""
        issues = self.system.check_consistency()
        if issues:
            self.out("Consistency issues detected: " + "; ".join(issues))
        else:
            self.out("System state is consistent.")

    # ------------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign the best rider and show the route.

        Args:
            args: Four coordinate tokens (prompted for if missing).
        """
        if len(args) < 4:
            args = self.read(
                "Enter restaurant_x restaurant_y customer_x customer_y: ").split()
        rx, ry, cx, cy = self.inputs.parse_coordinates(args)

        order = self.orders.create_order(rx, ry, cx, cy)
        new_rider = self.system.ensure_available_rider()
        rider = self.orders.dispatch(order)
        if rider is None:
            self.orders.cancel(order)
            raise InputError("no rider could be assigned (funds insufficient "
                             "or all riders are at capacity)")

        eta = estimate_ticks(rider, order)
        self.out(self.display.render_assignment(order, rider, eta, new_rider))
        stops = [order.res_pos, order.cus_pos]
        route = self.planner.full_route(rider.position, stops,
                                        [r.position for r in self.system.riders
                                         if r is not rider])
        self.out("Route map (rider route drawn with '*'):")
        self.out(self.display.render_map(riders=self.system.riders, route=route,
                                         orders=[order]))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds and every rider's state and order list."""
        self.out(f"Tick: {self.system.tick_count}")
        self.out(self.display.render_status(self.system.funds, self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Show details of every order."""
        self.out(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log of every rider."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(riders=self.system.riders,
                                         orders=self.orders.active_orders()))

    def cmd_step(self, args: List[str]) -> None:
        """Advance simulated time.

        Args:
            args: Optional tick count.
        """
        steps = self.inputs.parse_steps(args)
        for _ in range(steps):
            self.system.tick()
        issues = self.system.check_consistency()
        self.out(f"Advanced {steps} tick(s); now at tick {self.system.tick_count}. "
                 f"Completed orders: {len(self.orders.completed_orders())}.")
        if issues:
            self.out("Consistency issues: " + "; ".join(issues))

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file.

        Args:
            args: Optional file path.
        """
        path = save_state(args[0] if args else None)
        self.out(f"State saved to {path}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        self.system.stop()
        self.out("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (without program name). ``--debug``
            enables debug logging to stderr.

    Returns:
        Process exit code.
    """
    args = sys.argv[1:] if argv is None else argv
    level = logging.DEBUG if "--debug" in args else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
