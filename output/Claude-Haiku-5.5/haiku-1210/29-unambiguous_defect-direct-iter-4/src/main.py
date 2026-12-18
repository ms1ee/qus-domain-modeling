"""Command-line entry point for the Food Delivery Order Dispatch System.

Run with:  python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import config
import globalvar
import system
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderSubmission, submit_order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch")


class DispatchShell:
    """Interactive command loop that connects user commands to the simulation.

    Attributes:
        inputs: Input manager handling parsing and history.
        display: Display manager producing text and map output.
    """

    def __init__(self, inputs: InputManager, display: DisplayManager) -> None:
        """Create the shell.

        Args:
            inputs: Input manager instance.
            display: Display manager instance.
        """
        self.inputs = inputs
        self.display = display
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "tick": self.cmd_tick,
            "map": self.cmd_map,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _out(self, text: str = "") -> None:
        """Print a message through the input manager's writer."""
        self.inputs._writer(text)

    def run(self) -> None:
        """Run the read-execute loop until the running flag is cleared or input ends."""
        self._out("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while globalvar.get_value("running", True):
            line = self.inputs.read_line()
            if line is None:
                self._out("")
                break
            try:
                name, args = self.inputs.resolve_command(line)
            except InputError as exc:
                self._out(f"Error: {exc}")
                continue
            if not name:
                continue
            self.inputs.add_history(" ".join([name] + args))
            try:
                self._handlers[name](args)
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("Command '%s' failed.", name)
                self._out("An unexpected error occurred; the system state was preserved.")
        self._shutdown()

    def cmd_start(self, args: List[str]) -> None:
        """Handle ``start``: create an order, assign a rider, and show the route."""
        try:
            if args:
                coords = self.inputs.parse_coordinates(args)
            else:
                coords = self.inputs.prompt_coordinates()
                if coords is None:
                    self._out("Order entry cancelled.")
                    return
        except InputError as exc:
            self._out(f"Error: {exc}")
            return
        try:
            submission = submit_order(coords)
        except (ValueError, RuntimeError) as exc:
            self._out(f"Error: could not place order: {exc}")
            return
        self._print_submission(submission)

    def _print_submission(self, sub: OrderSubmission) -> None:
        """Print the result of an accepted order."""
        rider = sub.rider
        added = f"yes (Rider #{rider.rider_id})" if sub.new_rider_added else "no"
        self._out(f"Order #{sub.order.id} accepted.")
        self._out(f"  Restaurant grid point : {sub.restaurant}")
        self._out(f"  Customer grid point   : {sub.customer}")
        self._out(f"  New rider added       : {added}")
        self._out(f"  Assigned rider        : #{rider.rider_id} at ({rider.x}, {rider.y}), "
                  f"speed {sub.speed} units/tick")
        self._out(f"  Distance / ETA        : {sub.order.distance} units / "
                  f"{sub.eta_ticks} ticks")
        self._out("  Route map:")
        riders = globalvar.get_value("riders") or []
        self._out(self.display.render_map(riders=[rider], orders=[sub.order],
                                          route=sub.route[1:], start=sub.route[0]))

    def cmd_status(self, args: List[str]) -> None:
        """Handle ``status``: print funds and every rider's state."""
        self._out(self.display.render_status(
            tick=int(globalvar.get_value("tick", 0)),
            funds=int(globalvar.get_value("funds", 0)),
            riders=globalvar.get_value("riders") or [],
        ))

    def cmd_orders(self, args: List[str]) -> None:
        """Handle ``orders``: print the order history table."""
        self._out(self.display.render_orders(globalvar.get_value("orders") or []))

    def cmd_riders(self, args: List[str]) -> None:
        """Handle ``riders``: print the event log of every rider."""
        self._out(self.display.render_rider_logs(globalvar.get_value("riders") or []))

    def cmd_tick(self, args: List[str]) -> None:
        """Handle ``tick [n]``: advance the simulation clock."""
        try:
            count = self.inputs.parse_tick_count(args)
        except InputError as exc:
            self._out(f"Error: {exc}")
            return
        tick = int(globalvar.get_value("tick", 0))
        for _ in range(count):
            tick = system.tick_once()
        riders = globalvar.get_value("riders") or []
        busy = sum(1 for rider in riders if rider.orders)
        completed = sum(1 for order in globalvar.get_value("orders") or []
                        if order.status == "completed")
        self._out(f"Advanced {count} tick(s) to tick {tick}. Busy riders: {busy}/"
                  f"{len(riders)}, completed orders: {completed}.")

    def cmd_map(self, args: List[str]) -> None:
        """Handle ``map``: print the ASCII street map with riders and orders."""
        riders = globalvar.get_value("riders") or []
        orders = globalvar.get_value("orders") or []
        self._out(self.display.render_map(riders=riders, orders=orders))

    def cmd_history(self, args: List[str]) -> None:
        """Handle ``history``: list recently executed commands."""
        entries = self.inputs.history
        if not entries:
            self._out("No command history yet.")
            return
        for number, entry in enumerate(entries, start=1):
            self._out(f"  {number:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Handle ``help``: print the command reference."""
        self._out(DisplayManager.render_help())

    def cmd_quit(self, args: List[str]) -> None:
        """Handle ``quit``/``exit``: stop the main loop."""
        globalvar.set_value("running", False)
        self._out("Goodbye.")

    def _shutdown(self) -> None:
        """Persist the simulation state on exit; errors are reported, not raised."""
        try:
            path = system.save_state()
            self._out(f"State saved to {path}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self._out(f"Warning: state could not be saved ({exc}).")


def _configure_logging(level_name: str) -> None:
    """Configure root logging for the console."""
    level = getattr(logging, str(level_name).upper(), logging.WARNING)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default=None, help="Path to a JSON configuration file.")
    args = parser.parse_args(argv)

    system.init_system(args.config)
    _configure_logging(config.setting("log_level"))
    shell = DispatchShell(InputManager(), DisplayManager(PathPlanner()))
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
