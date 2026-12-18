"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--log-level INFO] [--log-file app.log]

Each command entered is one unit of simulated time (a "tick").
"""

import argparse
import json
import logging
import math
import sys
from typing import Dict, List, Optional

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (aliases in brackets):
  start [rx ry cx cy] [s]   Create an order (restaurant then customer, 0-800).
                            Prompts for values if not given.
  status [st]               Show system funds, riders and their orders.
  orders [o]                Show all orders with time, distance and rider.
  riders [r]                Show every recorded rider status change.
  map [m]                   Show the ASCII map with riders and orders.
  tick [t] [n]              Advance the simulation by n ticks (default 1).
  history [hist]            Show command history.
  save [path]               Save state to a JSON file.
  help [h, ?]               Show this help.
  quit [exit, q]            Exit the program.
Each command also advances the simulation by one tick."""

BANNER = "Food Delivery Dispatch Simulator - type 'help' for commands."


class SimulatorApp:
    """Runs the interactive command loop and dispatches commands."""

    def __init__(self, system: SystemManager, inputs: Optional[InputManager] = None,
                 display: Optional[DisplayManager] = None) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
            inputs: Input manager (created if omitted).
            display: Display manager (created if omitted).
        """
        self.system = system
        self.inputs = inputs or InputManager()
        self.display = display or DisplayManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def out(self, text: str = "") -> None:
        """Print a line of output."""
        print(text)

    def run(self) -> None:
        """Run the main loop until quit, EOF or interrupt."""
        self.out(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.out()
                break
            try:
                command, args = self.inputs.parse_command(line)
            except InputError as exc:
                self.out(f"Error: {exc}")
                continue
            if command is None:
                continue
            try:
                self.handlers[command](args)
            except InputError as exc:
                self.out(f"Input error: {exc}")
                continue
            except EOFError:
                self.out()
                break
            except Exception:  # error recovery keeps the program alive
                logger.exception("Unexpected error while running '%s'", command)
                self.out("Unexpected error occurred; system state was checked.")
            if command != "quit" and self.system.running:
                self._advance_one_tick()
        self.out("Goodbye.")

    def _advance_one_tick(self) -> None:
        """Run one simulation tick and repair any inconsistencies."""
        try:
            self.system.tick()
            issues = self.system.check_consistency()
            if issues:
                self.out(f"(Recovered {len(issues)} state inconsistency(ies); see log.)")
        except Exception:
            logger.exception("Tick failed")
            self.out("Warning: simulation tick failed; see log for details.")

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args: List[str]) -> None:
        """Create an order and dispatch it, showing the assigned route."""
        tokens = args if args else self.inputs.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y (0-800): ").split()
        values = self.inputs.parse_coordinates(tokens)
        order = self.system.create_order((values[0], values[1]), (values[2], values[3]))
        result = self.system.dispatch()
        recruited = result["recruited"]

        self.out(f"Order #{order.id} created.")
        self.out(f"  Restaurant grid point: {order.res_pos}")
        self.out(f"  Customer grid point:   {order.cus_pos}")
        self.out(f"  Street distance:       {order.distance}")
        if recruited:
            ids = ", ".join(f"#{r.rider_id}" for r in recruited)
            self.out(f"  New rider added: {ids} (funds now {self.system.funds})")
        else:
            self.out("  No new rider added.")

        rider = None
        for assigned_order, assigned_rider in result["assignments"]:
            if assigned_order is order:
                rider = assigned_rider
                break
        if rider is None:
            self.out(f"  Order #{order.id} is pending: no rider available "
                     f"(funds {self.system.funds}).")
            return

        waypoints = PathPlanner.plan_route(rider.position, [order.res_pos, order.cus_pos])
        length = PathPlanner.path_length(rider.position, waypoints)
        ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
        trace = PathPlanner.trace_points(rider.position, waypoints)
        queued = rider.active_order_count() - 1
        self.out(f"  Assigned to rider #{rider.rider_id} "
                 f"(speed {rider.speed} units/tick).")
        self.out(f"  Route length: {length} units; estimated time: {ticks} tick(s)"
                 + (f"; queued behind {queued} open order(s)" if queued > 0 else ""))
        self.out(self.display.render_map(self.system.riders,
                                         self.system.active_orders(), trace))

    def cmd_status(self, args: List[str]) -> None:
        """Show system funds and rider snapshot."""
        self.out(self.display.render_status(
            self.system.funds, self.system.tick_count, self.system.riders,
            len(self.system.order_manager.pending_orders())))

    def cmd_orders(self, args: List[str]) -> None:
        """Show all orders."""
        self.out(self.display.render_orders(self.system.order_manager.all_orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show rider status-change logs."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.out(self.display.render_map(self.system.riders, self.system.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by several ticks."""
        count = self.inputs.parse_positive_int(args, default=1, maximum=1000)
        for _ in range(count):
            self._advance_one_tick()
        self.out(f"Advanced {count} tick(s); now at tick {self.system.tick_count}.")

    def cmd_history(self, args: List[str]) -> None:
        """Show the command history."""
        if not self.inputs.history:
            self.out("No history yet.")
            return
        for index, line in enumerate(self.inputs.history, start=1):
            self.out(f"{index:>4}  {line}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the simulation state to JSON."""
        path = self.system.save_state(args[0] if args else None)
        self.out(f"State saved to {path}.")

    def cmd_help(self, args: List[str]) -> None:
        """Show command help."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)


def load_config(path: Optional[str]) -> Optional[Dict]:
    """Load a JSON configuration file.

    Args:
        path: Path to the JSON file, or None.

    Returns:
        Parsed configuration dict, or None if no path was given.

    Raises:
        ValueError: If the file does not contain a JSON object.
    """
    if not path:
        return None
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Configuration file must contain a JSON object")
    return data


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--log-file", help="Write logs to this file")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        filename=args.log_file,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"Error loading configuration: {exc}. Using defaults.")
        logger.error("Configuration load failed: %s", exc)
        config = None

    system = init_system(config)
    app = SimulatorApp(system)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
