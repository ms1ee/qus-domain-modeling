"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config PATH] [--debug]

Modules under src/ import each other by their top-level names, so run the
program as a script (as above) rather than as a package.
"""

import argparse
import logging
import math
import sys
from typing import Any, Callable, Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner, route_length
from system import SystemManager, load_config

logger = logging.getLogger("dispatch")

WELCOME = ("Food Delivery Dispatch Simulator. Type 'help' for commands, "
           "'quit' to exit.")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant, then customer; 0-1000).
                       Without arguments you will be prompted for each value.
  tick [n]             Advance the simulation by n ticks (default 1).
  status               Funds, time, rider states and a consistency check.
  orders               All orders with timing, distance and assigned rider.
  riders               Status-change log for every rider.
  map                  ASCII map with riders and active orders.
  save [path]          Save the system state to JSON (default dispatch_state.json).
  history              Show recent commands.
  help                 Show this help.
  quit / exit          Leave the program.
Shortcuts: s=start st=status o=orders r=riders m=map t=tick h=help q=quit
           !! repeats the previous command."""


class Dispatcher:
    """Application controller that maps commands to system operations."""

    def __init__(self, config: Optional[Dict[str, int]] = None,
                 reader: Optional[Callable[[str], str]] = None,
                 writer: Optional[Callable[..., None]] = None) -> None:
        """Build all managers.

        Args:
            config: System parameters (see system.DEFAULT_CONFIG).
            reader: Optional line reader (for scripted input).
            writer: Optional output function (defaults to print).
        """
        self.out = writer or print
        self.system = SystemManager(config)
        self.orders = OrderManager(self.system)
        self.display = DisplayManager()
        self.inp = InputManager(reader, self.out)
        self.planner = PathPlanner()
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.handle_start,
            "tick": self.handle_tick,
            "status": self.handle_status,
            "orders": self.handle_orders,
            "riders": self.handle_riders,
            "map": self.handle_map,
            "save": self.handle_save,
            "history": lambda _args: self.inp.show_history(),
            "help": lambda _args: self.out(HELP_TEXT),
            "quit": self.handle_quit,
        }

    # ------------------------------------------------------------------ #
    # Simulation helpers
    # ------------------------------------------------------------------ #
    def step_simulation(self) -> None:
        """Advance one tick: move riders, then dispatch waiting orders."""
        self.system.tick()
        self.orders.dispatch_pending()

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def handle_start(self, args: List[str]) -> None:
        """Create an order, assign it, show the route and run until delivered."""
        if args:
            try:
                coords = self.inp.parse_coordinates(args)
            except ValueError as exc:
                self.out(f"Invalid input: {exc}")
                return
        else:
            coords = self.inp.prompt_coordinates()
            if coords is None:
                self.out("Order cancelled.")
                return
        try:
            order = self.orders.create_order(*coords)
        except ValueError as exc:
            self.out(f"Invalid input: {exc}")
            return

        result = self.orders.submit(order)
        new_rider = result["new_rider"]
        rider = result["rider"]
        self.out(f"Order #{order.id} created")
        self.out(f"  Restaurant grid point: {order.res_pos}")
        self.out(f"  Customer grid point:   {order.cus_pos}")
        if new_rider is not None:
            self.out(f"  New rider added: yes (rider #{new_rider.rider_id}, "
                     f"cost {self.system.config['recruit_cost']})")
        else:
            self.out("  New rider added: no")
        if rider is None:
            self.out("  No rider available; the order stays pending until a rider is free.")
            return

        route = self.planner.plan_route(rider.position, [order.res_pos, order.cus_pos])
        total = route_length(route)
        est = math.ceil(total / rider.speed) if rider.speed > 0 else 0
        self.out(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")
        self.out(f"  Route distance: {total} units, estimated time: {est} ticks")
        self.out(self.display.render_map(riders=[rider], orders=[order], route=route))

        max_ticks = self.system.config["max_ticks_per_order"]
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.step_simulation()
            ticks += 1
        if order.status == "completed":
            self.out(f"Order #{order.id} delivered at tick {order.complete_tick} "
                     f"(time taken {order.time_taken} ticks, "
                     f"efficiency {order.efficiency:.2f} units/tick)")
        else:
            self.out(f"Order #{order.id} still in progress after {ticks} ticks; "
                     f"use 'tick' or 'orders' to follow it.")

    def handle_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                self.out("Usage: tick [n] where n is a positive integer.")
                return
            if not 1 <= count <= 1000:
                self.out("Tick count must be between 1 and 1000.")
                return
        completed_before = len(self.orders.completed_orders())
        for _ in range(count):
            self.step_simulation()
        newly = len(self.orders.completed_orders()) - completed_before
        self.out(f"Advanced {count} tick(s); current time {self.system.time}; "
                 f"orders delivered in this step: {newly}; "
                 f"pending: {self.orders.pending_count()}")

    def handle_status(self, _args: List[str]) -> None:
        """Print the system status snapshot."""
        issues = self.system.check_consistency()
        self.out(self.display.format_status(self.system.funds, self.system.time,
                                            self.system.riders, issues))

    def handle_orders(self, _args: List[str]) -> None:
        """Print the order table."""
        self.out(self.display.format_orders(globalvar.get_value("orders") or []))

    def handle_riders(self, _args: List[str]) -> None:
        """Print the rider status-change log."""
        self.out(self.display.format_rider_log(self.system.riders))

    def handle_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in (globalvar.get_value("orders") or [])
                  if o.status != "completed"]
        self.out(self.display.render_map(riders=self.system.riders, orders=active))

    def handle_save(self, args: List[str]) -> None:
        """Save the system snapshot to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        if self.system.save_state(path):
            self.out(f"State saved to {path}")
        else:
            self.out(f"Could not save state to {path}; see log for details.")

    def handle_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)
        self.out("Goodbye.")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def dispatch(self, cmd: str, args: List[str]) -> None:
        """Route a parsed command to its handler."""
        if not cmd:
            return
        handler = self._handlers.get(cmd)
        if handler is None:
            self.out(f"Unknown command '{cmd}'. Type 'help' for the command list.")
            return
        handler(args)

    def run(self) -> None:
        """Run the interactive command loop until quit or end of input."""
        self.out(WELCOME)
        while globalvar.get_value("running"):
            try:
                cmd, args = self.inp.read_command()
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            try:
                self.dispatch(cmd, args)
            except Exception as exc:  # noqa: BLE001 - keep the program alive
                logger.exception("error while processing command %r", cmd)
                self.out(f"Error: {exc}. The system state has been repaired; "
                         f"please try again.")
                self.system.repair_all()


def configure_logging(debug: bool) -> None:
    """Configure logging to dispatch.log (and stderr when debugging)."""
    handlers: List[logging.Handler] = []
    try:
        handlers.append(logging.FileHandler("dispatch.log", encoding="utf-8"))
    except OSError:
        handlers.append(logging.StreamHandler(sys.stderr))
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, set up logging and run the dispatcher.

    Args:
        argv: Optional argument list (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="log debug output to stderr")
    args = parser.parse_args(argv)
    configure_logging(args.debug)
    config = load_config(args.config)
    try:
        Dispatcher(config).run()
    except Exception:  # noqa: BLE001 - last-resort error reporting
        logger.exception("fatal error")
        print("Fatal error; see dispatch.log for details.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
