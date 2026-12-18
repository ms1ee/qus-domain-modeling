"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--debug]
"""

import argparse
import logging
import math
import sys
from typing import Any, Callable, Dict, List

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [s]  Create an order (restaurant, then customer).
                            Coordinates are integers 0-1000.
  status               [t]  Funds, tick, and every rider's state and orders.
  orders               [o]  Table of all orders with metrics.
  riders               [r]  Status-change log of every rider.
  map                  [m]  ASCII map with riders and active orders.
  tick [n]             [w]  Advance the simulation by n ticks (default 1).
  save [path]               Save state to JSON (default dispatch_state.json).
  history              [hist] Show command history.
  !!                        Repeat the previous command.
  help                 [h]  Show this help.
  quit                 [q]  Exit (also: exit, x).
"""


class Simulator:
    """Interactive controller tying together all simulator modules."""

    def __init__(self, reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Initialise the system and the interface components.

        Args:
            reader: Function used to read user input.
            writer: Function used to print output.
        """
        self.system: SystemManager = init_system()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(reader)
        self.write = writer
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

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit, EOF or interrupt."""
        self.write("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_line()
            except (EOFError, KeyboardInterrupt):
                self.write("\nExiting.")
                break
            if not line:
                continue
            if line == "!!":
                previous = self.inputs.last_command()
                if previous is None:
                    self.write("No previous command to repeat.")
                    continue
                line = previous
                self.write(f"Repeating: {line}")
            self.inputs.record(line)
            try:
                self.dispatch(line)
            except InputError as exc:
                self.write(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Command failed: %s", line)
                self.write("An internal error occurred; system state was repaired.")
                self.system.repair()

    def dispatch(self, line: str) -> None:
        """Parse a line and run the matching command handler."""
        command, args = self.inputs.parse(line)
        if not command:
            return
        handler = self._handlers.get(command)
        if handler is None:
            self.write(f"Unknown command '{command}'. Type 'help' for commands.")
            return
        handler(args)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _try_assign_pending(self) -> List[Any]:
        """Recruit if demand requires it, then assign all pending orders."""
        pending = len(self.orders.pending_orders())
        if pending:
            self.system.maybe_recruit(pending)
        return self.orders.assign_pending()

    # ------------------------------------------------------------------
    # Commands
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign and show the route."""
        if args:
            rx, ry, cx, cy = self.inputs.parse_coordinates(args)
        else:
            rx, ry, cx, cy = self.inputs.prompt_coordinates()

        order = self.orders.create_order((rx, ry), (cx, cy))
        pending = len(self.orders.pending_orders())
        new_rider = self.system.maybe_recruit(pending)
        self.orders.assign_pending()

        self.write(f"Order #{order.id} created.")
        self.write(f"  Restaurant grid point: {order.res_pos} "
                   f"(input {order.raw_res_pos})")
        self.write(f"  Customer grid point  : {order.cus_pos} "
                   f"(input {order.raw_cus_pos})")
        if new_rider is not None:
            self.write(f"  New rider added: R{new_rider.rider_id} "
                       f"(cost 500, funds now {self.system.funds})")
        else:
            self.write("  No new rider added.")

        rider = self.system.get_rider(order.rider_id) if order.rider_id else None
        if rider is None:
            self.write("  No rider is available; the order stays pending.")
            return

        self.write(f"  Assigned to R{rider.rider_id} "
                   f"(status: {rider.state_name}, position: {rider.position}, "
                   f"active orders: {len(rider.active_orders())})")
        points = rider.planned_route()
        self.write(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders(),
            route_start=rider.position,
            route_points=points))
        self.write(self.display.render_route_summary(rider, points))

    def cmd_status(self, _args: List[str]) -> None:
        """Print the system snapshot."""
        self.write(self.display.render_status(
            self.system.funds, self.system.tick, self.system.riders))

    def cmd_orders(self, _args: List[str]) -> None:
        """Print the table of all orders."""
        self.write(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print the status-change log of every rider."""
        self.write(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        self.write(self.display.render_map(
            riders=self.system.riders,
            orders=self.orders.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulated clock by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError("tick count must be an integer.") from None
            if not 1 <= steps <= 1000:
                raise InputError("tick count must be between 1 and 1000.")
        before = len(self.orders.completed_orders())
        for _ in range(steps):
            self.system.advance(1)
            self._try_assign_pending()
        completed = len(self.orders.completed_orders()) - before
        self.write(f"Advanced {steps} tick(s). Current tick: {self.system.tick}. "
                   f"Orders completed: {completed}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save_state(path)
        except OSError as exc:
            self.write(f"Could not save state: {exc}")
            return
        self.write(f"State saved to {path}.")

    def cmd_history(self, _args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.history:
            self.write("No commands yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            self.write(f"{index:>4}  {line}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print the command reference."""
        self.write(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)
        self.write("Goodbye.")


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to ``sys.argv``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        import readline  # noqa: F401 - enables line editing and history
    except ImportError:
        pass
    simulator = Simulator()
    simulator.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
