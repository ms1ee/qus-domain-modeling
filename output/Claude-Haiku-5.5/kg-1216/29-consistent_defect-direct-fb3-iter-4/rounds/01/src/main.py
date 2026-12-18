"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with::

    python src/main.py [--config settings.json] [--log-file dispatch.log]

Commands:
    start  - create an order, dispatch it and simulate until delivered
    status - funds and rider snapshot
    orders - order table
    riders - rider event log
    map    - ASCII map of riders and active orders
    tick N - advance simulated time by N ticks
    save   - write system state to JSON
    history, help, quit
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

from display import DisplayManager
from globalvar import get_value, set_value
from input_manager import InputManager
from order import OrderManager
from order_model import ORDER_COMPLETED
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start rx ry cx cy   Create an order (restaurant then customer, 0-1000) and
                      simulate until it is delivered (aliases: s)
  status              Show system funds and every rider (alias: st)
  orders              Show all orders (alias: o)
  riders              Show every rider status change (alias: r)
  map                 Show the ASCII map (alias: m)
  tick [n]            Advance simulated time by n ticks (default 1) (alias: t)
  save [file]         Save state to JSON (default dispatch_state.json)
  history             Show command history
  !! / !n             Repeat last command / repeat history entry n
  help                Show this help (alias: ?)
  quit                Exit (aliases: exit, q)"""


def _completed_count() -> int:
    """Return how many orders have been completed so far."""
    return sum(1 for o in get_value("orders", []) if o.status == ORDER_COMPLETED)


class DispatchApp:
    """Interactive command loop tying together all simulator modules."""

    MAX_MANUAL_TICKS = 10000

    def __init__(
        self,
        system: SystemManager,
        reader: Callable[[str], str] = input,
        writer: Callable[..., None] = print,
    ) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            reader: Function used to read user input.
            writer: Function used to print output.
        """
        self.system = system
        self.orders = OrderManager(system)
        self.display = DisplayManager()
        self.inp = InputManager(reader)
        self._write = writer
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

    def write(self, text: str = "") -> None:
        """Print a line of output."""
        self._write(text)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        self.write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.write()
                break
            try:
                command_text = self.inp.resolve_shortcut(line)
                if not command_text:
                    continue
                self.inp.record(command_text)
                self.execute(command_text)
            except ValueError as exc:
                self.write(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected error while executing %r", line)
                self.write("Internal error occurred; checking system state.")
                for issue in self.system.check_consistency():
                    self.write(f"  repaired: {issue}")

    def execute(self, line: str) -> None:
        """Parse and dispatch one command line.

        Args:
            line: Command text.
        """
        name, args = self.inp.parse_command(line)
        self._handlers[name](args)

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and simulate until delivered.

        Args:
            args: Four coordinate tokens, or empty to be prompted.
        """
        tokens = args
        if not tokens:
            raw = self.inp.read_line(
                "Enter restaurant x y and customer x y (0-1000): "
            )
            tokens = raw.replace(",", " ").split()
        values = InputManager.parse_coordinates(tokens)
        order = self.orders.create_order(*values)

        self.write(f"Order {order.id}: restaurant grid point {order.res_pos}, "
                   f"customer grid point {order.cus_pos}")

        rider, recruited = self.orders.dispatch(order)
        if recruited and rider is not None:
            self.write(f"New rider {rider.rider_id} recruited "
                       f"(funds now {self.system.funds}).")
        if rider is None:
            self.write("No rider available and recruitment is not possible; "
                       "order is pending.")
            return

        speed = rider.speed
        self.write(f"Assigned to rider {rider.rider_id} at {rider.position} "
                   f"(speed {speed} units/tick).")

        trail = [rider.position]
        max_ticks = self.system.get_setting("max_ticks_per_order")
        ticks = 0
        while order.status != ORDER_COMPLETED and ticks < max_ticks:
            self.orders.dispatch_pending()
            self.system.advance_tick()
            ticks += 1
            if rider.position != trail[-1]:
                trail.append(rider.position)

        if order.status != ORDER_COMPLETED:
            self.write(f"Order {order.id} not completed within {max_ticks} ticks.")
            return

        self.write(self.display.format_order_summary(order, rider, speed, ticks))
        self.write("")
        self.write(self.display.render_map(riders=[rider], orders=[order], trail=trail))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds and rider details after a consistency check."""
        for issue in self.system.check_consistency():
            self.write(f"  repaired: {issue}")
        self.write(self.display.format_status(self.system.funds, self.system.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Show the order table."""
        self.write(self.display.format_orders(get_value("orders", [])))

    def cmd_riders(self, args: List[str]) -> None:
        """Show every recorded rider status change."""
        self.write(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        active = [o for o in get_value("orders", []) if o.status != ORDER_COMPLETED]
        self.write(self.display.render_map(riders=self.system.riders, orders=active))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance simulated time by the requested number of ticks.

        Args:
            args: Optional single integer tick count.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError as exc:
                raise ValueError("tick expects a whole number of ticks.") from exc
        if steps < 1 or steps > self.MAX_MANUAL_TICKS:
            raise ValueError(f"tick count must be between 1 and {self.MAX_MANUAL_TICKS}.")
        before = _completed_count()
        for _ in range(steps):
            self.orders.dispatch_pending()
            self.system.advance_tick()
        self.write(
            f"Advanced {steps} tick(s); now at tick {self.system.tick}. "
            f"Orders completed this run: {_completed_count() - before}. "
            f"Pending: {len(self.orders.pending)}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the system snapshot to a JSON file.

        Args:
            args: Optional output file path.
        """
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"Could not save state to '{path}': {exc}") from exc
        self.write(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the numbered command history."""
        if not self.inp.history:
            self.write("History is empty.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            self.write(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        self.write(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.write("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--log-file", default="dispatch.log", help="log file path")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        filename=args.log_file,
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        system = init_system(args.config)
    except (OSError, ValueError) as exc:
        print(f"Startup error: {exc}", file=sys.stderr)
        return 1

    app = DispatchApp(system)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
