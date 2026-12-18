"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

Each iteration of the main loop processes one command and then advances the
simulation by ``config.TICKS_PER_COMMAND`` ticks (one tick per iteration by
default). The ``tick [n]`` command advances the clock by ``n`` ticks instead.
"""

import logging
import math
import os
import sys
from typing import Callable, Dict, List, Optional, Sequence

import config
import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from order import NoRiderAvailableError, OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger("dispatch")

WELCOME_TEXT = (
    "Food Delivery Dispatch Simulator\n"
    "Map: 800x800 units, 8x8 grid of 100-unit cells. Type 'help' for commands."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer coordinates, 0-800)
  status  (t)          Show system funds, riders and their orders
  orders  (o)          Show details for all orders
  riders  (r)          Show every recorded rider status change
  map     (m)          Show the ASCII map with riders and active orders
  tick [n] (n)         Advance the simulation by n ticks (default 1)
  save [file] (sv)     Save parameters, riders and order history to JSON
  history (hist)       Show previously entered commands
  !!                   Repeat the previous command
  help    (h, ?)       Show this help
  quit / exit (q, x)   Leave the program
"""


class DispatchApp:
    """Interactive application wiring input, orders and display together."""

    TIME_FREE_COMMANDS = ("tick", "quit", "exit", "help", "history")

    def __init__(
        self,
        input_manager: InputManager,
        display: DisplayManager,
        order_manager: OrderManager,
        out: Callable[..., None] = print,
    ) -> None:
        """Create the application.

        Args:
            input_manager: Command reader and parser.
            display: Formatter for status text and the map.
            order_manager: Order creation and assignment service.
            out: Output function used for all messages.
        """
        self.input = input_manager
        self.display = display
        self.orders = order_manager
        self.out = out
        self.system = system.SystemManager()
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
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> int:
        """Run the interactive loop until quit, EOF or interrupt.

        Returns:
            Process exit status (0 on normal exit).
        """
        self.out(WELCOME_TEXT)
        while self.system.running:
            try:
                raw = self.input.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break

            try:
                line = self.input.expand(raw)
            except ValueError as exc:
                self.out(f"Error: {exc}")
                continue
            if not line.strip():
                continue
            self.input.add_history(line)

            command, args = self.input.parse_command(line)
            handler = self._handlers.get(command)
            if handler is None:
                self.out(f"Unknown command '{command}'. Type 'help' for the command list.")
                self._advance_time(command)
                continue

            try:
                handler(args)
            except NoRiderAvailableError as exc:
                self.out(f"Error: {exc}")
            except (ValueError, RuntimeError, OSError) as exc:
                logger.warning("Command '%s' failed: %s", command, exc)
                self.out(f"Error: {exc}")
            except Exception as exc:  # recovery: keep the program running
                logger.exception("Unexpected failure in command '%s'", command)
                self.out(f"Unexpected error: {exc}")

            self._advance_time(command)
        return 0

    def _advance_time(self, command: str) -> None:
        """Advance the simulated clock unless the command controls time itself."""
        if command in self.TIME_FREE_COMMANDS:
            return
        self.system.tick(config.TICKS_PER_COMMAND)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and print the route summary."""
        if args:
            coords = self.input.parse_coordinates(args)
        else:
            coords_or_none = self.input.prompt_coordinates()
            if coords_or_none is None:
                self.out("Order entry cancelled.")
                return
            coords = coords_or_none

        order = self.orders.create_order(coords)
        try:
            rider = self.orders.assign_order(order)
        except NoRiderAvailableError:
            self.orders.remove_order(order)
            raise

        self.out(self._describe_order(order))
        self.out(f"Order {order.id} created at tick {order.start_tick}.")
        self.out(
            f"Restaurant: input {order.raw_res_pos} -> cell center {order.res_pos} "
            f"(grid col {order.res_pos[0] // config.CELL_SIZE}, row {order.res_pos[1] // config.CELL_SIZE})"
        )
        self.out(
            f"Customer  : input {order.raw_cus_pos} -> cell center {order.cus_pos} "
            f"(grid col {order.cus_pos[0] // config.CELL_SIZE}, row {order.cus_pos[1] // config.CELL_SIZE})"
        )
        if order.recruited:
            self.out(f"New rider added: yes (rider {rider.rider_id}, funds now {self.system.funds})")
        else:
            self.out("New rider added: no")
        queued = len(rider.orders) - 1
        self.out(
            f"Assigned rider {rider.rider_id}: position ({rider.x},{rider.y}), "
            f"speed {rider.speed} units/tick, state {rider.state_name}, "
            f"{queued} order(s) ahead in queue."
        )

        route = PathPlanner.plan_route(rider.position, order.res_pos, order.cus_pos)
        route_units = max(len(route) - 1, 0)
        estimated_ticks = math.ceil(route_units / rider.speed) if route_units else 0
        self.out(
            f"Estimated route: {route_units} units, about {estimated_ticks} tick(s) "
            "from the rider's current position (queued orders not included)."
        )
        self.out("Route map:")
        self.out(self.display.render_map(riders=[rider], orders=[order], route=route))

    def _describe_order(self, order: Order) -> str:
        """Return a short header line for an order."""
        return f"=== Order {order.id} accepted ==="

    def cmd_status(self, args: List[str]) -> None:
        """Print the status snapshot."""
        self.out(self.display.format_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        self.out(self.display.format_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status change log."""
        self.out(self.display.format_rider_log())

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        riders: List[Rider] = globalvar.get_value("riders") or []
        self.out(
            self.display.render_map(riders=riders, orders=self.orders.active_orders())
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` ticks (default 1)."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not a valid tick count") from None
        if not 1 <= count <= 100000:
            raise ValueError("tick count must be between 1 and 100000")
        self.system.tick(count)
        self.out(f"Advanced {count} tick(s). Current tick: {self.system.tick_count}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save state to a JSON file."""
        path = args[0] if args else config.DEFAULT_STATE_FILE
        self.system.save_state(path)
        self.out(f"State saved to {os.path.abspath(path)}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.input.history:
            self.out("No commands entered yet.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def _configure_logging() -> None:
    """Configure logging from the DISPATCH_LOG_LEVEL environment variable."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments without the program name. Defaults to
            ``sys.argv[1:]``. The first argument optionally names a JSON
            configuration file.

    Returns:
        Process exit status.
    """
    _configure_logging()
    arguments = list(sys.argv[1:] if argv is None else argv)
    config_path = arguments[0] if arguments else config.DEFAULT_CONFIG_FILE

    try:
        if system.load_config(config_path):
            print(f"Loaded configuration from {config_path}")
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring configuration file %s: %s", config_path, exc)
        print(f"Warning: could not load configuration ({exc}); using defaults.")

    system.init_system()
    app = DispatchApp(InputManager(), DisplayManager(), OrderManager())
    try:
        return app.run()
    except KeyboardInterrupt:
        print()
        return 0


if __name__ == "__main__":
    sys.exit(main())
