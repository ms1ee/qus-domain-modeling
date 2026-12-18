"""Interactive command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--config path/to/config.json] [--debug]

Each ``tick`` advances the simulation; orders are dispatched to riders
automatically when they are created or when time advances.
"""

import logging
import sys
from typing import Callable, Dict, List, Optional, Sequence

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_STATE_PATH = "dispatch_state.json"

HELP_TEXT = """Commands (shortcuts in parentheses):
  start (s) [rx ry cx cy]  Place an order: restaurant x/y and customer x/y (0-1000).
                           Prompts for values if omitted.
  status (st)              Show system funds, riders, and their orders.
  orders (o)               Show all orders with time, distance, and rider.
  riders (r)               Show every rider status change log.
  map (m)                  Show the ASCII map with riders and orders.
  tick (t) [n]             Advance the simulation by n ticks (default 1).
  save (w) [path]          Save riders, orders, and settings to a JSON file.
  history (hist)           Show command history.
  !! / !n                  Repeat the last command / history entry n.
  help (h, ?)              Show this help.
  quit (q, exit)           Exit the program."""


class DispatchApp:
    """Coordinates command parsing, execution, and output for the simulator."""

    MAX_TICKS_PER_COMMAND = 10000

    def __init__(
        self,
        system: SystemManager,
        orders: OrderManager,
        display: Optional[DisplayManager] = None,
        inp: Optional[InputManager] = None,
        planner: Optional[PathPlanner] = None,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
        state_path: str = DEFAULT_STATE_PATH,
    ) -> None:
        """Create the application.

        Args:
            system: System manager (funds, riders, clock).
            orders: Order manager (creation, queueing, assignment).
            display: Output renderer.
            inp: Input parser and history.
            planner: Path planner used for route previews.
            input_func: Function used to read commands.
            output: Function used to print responses.
            state_path: Default file for the ``save`` command.
        """
        self.system = system
        self.orders = orders
        self.display = display or DisplayManager()
        self.inp = inp or InputManager()
        self.planner = planner or PathPlanner()
        self.input_func = input_func
        self.output = output
        self.state_path = state_path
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
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the interactive loop until quit, EOF, or interrupt."""
        self.output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                raw = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            try:
                self.execute(raw)
            except InputError as exc:
                self.output(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the session alive
                logger.exception("Unexpected error while executing %r", raw)
                self.output(f"Unexpected error: {exc}. System state preserved; try again.")
        self.output("Goodbye.")

    def execute(self, raw: str) -> None:
        """Parse and run one command line.

        Args:
            raw: Raw user input.

        Raises:
            InputError: If the input is invalid.
        """
        line = self.inp.expand(raw)
        if not line:
            return
        self.inp.record(line)
        command, args = self.inp.parse(line)
        if not command:
            return
        self._handlers[command](args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create and dispatch a new order, then show the assigned route.

        Args:
            args: Optional four coordinate tokens; prompts when empty.
        """
        if args:
            coords = self.inp.parse_coordinates(args)
        else:
            coords = self.inp.prompt_coordinates(self.input_func, self.output)
            if coords is None:
                self.output("Order cancelled.")
                return
        order = self.orders.create_order(coords[:2], coords[2:])
        results = self.orders.dispatch_pending(self.system)
        mine = next((item for item in results if item["order"] is order), None)
        if mine is None:
            self.output(
                f"Order #{order.id} queued: no rider available "
                f"(funds={self.system.funds}). It will be retried on the next tick."
            )
            return
        rider = mine["rider"]
        route = self.planner.build_multi_route([rider.location, order.res_pos, order.cus_pos])
        distance = self.planner.route_length(route)
        eta = self.planner.estimate_ticks(distance, rider.speed)
        self.output(
            self.display.render_start_result(
                order,
                rider,
                mine["recruited"],
                route,
                distance,
                eta,
                self.system.riders,
                self.orders.orders,
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self.output(
            self.display.render_status(self.system.funds, self.system.riders, self.system.tick)
        )

    def cmd_orders(self, args: List[str]) -> None:
        """Show all order details."""
        self.output(self.display.render_orders(self.orders.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status change log of every rider."""
        self.output(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.output(self.display.render_map(self.system.riders, self.orders.orders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional number of ticks.

        Raises:
            InputError: If the count is not a positive integer within limits.
        """
        count = 1 if not args else self.inp.parse_int(args[0], "tick count")
        if not 1 <= count <= self.MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {self.MAX_TICKS_PER_COMMAND}.")
        for _ in range(count):
            self.system.advance(1)
            self.orders.dispatch_pending(self.system)
        for issue in self.system.check_consistency():
            logger.warning("Consistency check: %s", issue)
        self.output(f"Advanced {count} tick(s). Current tick: {self.system.tick}.")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the system state to a JSON file.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else self.state_path
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.output(f"Could not save state to {path}: {exc}")
            return
        self.output(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.inp.history:
            self.output("History is empty.")
            return
        self.output(
            "\n".join(f"{index:>3}  {entry}" for index, entry in enumerate(self.inp.history, 1))
        )

    def cmd_help(self, args: List[str]) -> None:
        """Show available commands."""
        self.output(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in args else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config_path = None
    if "--config" in args:
        index = args.index("--config")
        if index + 1 < len(args):
            config_path = args[index + 1]
        else:
            print("Missing value for --config; using default settings.")

    system = init_system(config_path)
    orders = OrderManager()
    app = DispatchApp(system=system, orders=orders)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
