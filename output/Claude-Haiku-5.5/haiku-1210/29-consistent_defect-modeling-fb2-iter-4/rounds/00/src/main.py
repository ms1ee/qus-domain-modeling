"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py

The simulation clock advances one tick per ``tick`` iteration of the main
loop. Each loop iteration reads one command, executes it with error
protection, and checks system consistency.
"""

import logging
import math
import sys
from typing import Any, Dict, Optional

from config import load_config
from display import DisplayManager
from input_manager import HELP_TEXT, InputError, InputManager
from path_planner import default_planner, manhattan
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

BANNER = ("Food Delivery Order Dispatch System\n"
          "Type 'help' for commands. Grid: 8x8 cells of 100 units.")


def setup_logging(config: Dict[str, Any]) -> None:
    """Configure logging to stderr and, if possible, to a log file."""
    level = getattr(logging, str(config.get("log_level", "WARNING")).upper(),
                    logging.WARNING)
    handlers = [logging.StreamHandler(sys.stderr)]
    log_file = config.get("log_file")
    if log_file:
        try:
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError as exc:
            sys.stderr.write(f"Warning: cannot open log file: {exc}\n")
    logging.basicConfig(
        level=level,
        handlers=handlers,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


class Application:
    """Interactive command loop wiring together all managers.

    Attributes:
        system: The SystemManager holding the simulation state.
        inputs: The InputManager that parses commands.
        display: The DisplayManager that renders output.
        out: Output function (defaults to print).
    """

    def __init__(self, system: SystemManager, inputs: InputManager,
                 display: DisplayManager, out=print) -> None:
        self.system = system
        self.inputs = inputs
        self.display = display
        self.out = out
        self.handlers = {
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
        """Run the main loop until the system stops or input ends."""
        self.out(BANNER)
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
                if not line.strip():
                    continue
                self.execute(line)
            except KeyboardInterrupt:
                self.out("\nInterrupted. Exiting.")
                self.system.stop()
                break
            except InputError as exc:
                self.out(f"Input error: {exc}")
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Unexpected error while executing command")
                self.out("An unexpected error occurred; state was preserved. "
                         "See the log for details.")
            self._check_state()

    def _check_state(self) -> None:
        """Report any internal consistency problems."""
        for issue in self.system.check_consistency():
            logger.error("Consistency check failed: %s", issue)
            self.out(f"Warning: system state issue: {issue}")

    def execute(self, line: str) -> None:
        """Expand history shortcuts, record and dispatch one command line."""
        expanded = self.inputs.expand_history(line)
        command, args = self.inputs.parse_command(expanded)
        if command is None:
            return
        self.inputs.record(expanded)
        self.handlers[command](args)

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def cmd_start(self, args) -> None:
        """Place an order and show the assigned rider's route."""
        if args:
            tokens = args
        else:
            tokens = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        coords = self.inputs.parse_coordinates(tokens)
        res_pos, cus_pos = coords[0:2], coords[2:4]
        result = self.system.submit_order(res_pos, cus_pos)
        order = result["order"]
        self.out(f"Order #{order.id} created.")
        self.out(f"New rider added: {'yes' if result['new_rider'] else 'no'}")
        rider = result["rider"]
        if rider is None:
            self.out(f"No rider available; order #{order.id} stays pending. "
                     f"Funds: {self.system.funds}")
            return

        leg_a, _ = default_planner.plan_route(rider.position,
                                              order.restaurant_pos)
        leg_b, _ = default_planner.plan_route(order.restaurant_pos,
                                              order.customer_pos)
        route_points = [rider.position] + leg_a + leg_b
        distance = sum(manhattan(a, b)
                       for a, b in zip(route_points, route_points[1:]))
        eta = math.ceil(distance / rider.speed) if rider.speed else 0
        self.out(f"Assigned to rider #{rider.rider_id} "
                 f"(state: {rider.state_name}, active orders: {rider.load()})")
        self.out(self.display.render_route_summary(
            order, rider, route_points, distance, eta))

    def cmd_status(self, args) -> None:
        """Show system funds, riders and their order lists."""
        self.out(self.display.render_status(self.system))

    def cmd_orders(self, args) -> None:
        """Show every order's timing, locations, distance and rider."""
        self.out(self.display.render_orders(self.system.order_manager.all_orders))

    def cmd_riders(self, args) -> None:
        """Show the status-change log of every rider."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args) -> None:
        """Show the ASCII map with riders and active orders."""
        self.out(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders()))

    def cmd_tick(self, args) -> None:
        """Advance the simulation by one or more ticks."""
        count = self.inputs.parse_tick_count(args)
        self.system.tick(count)
        completed = len(self.system.order_manager.completed_orders)
        self.out(f"Advanced {count} tick(s). Simulated time: "
                 f"{self.system.simulated_time}. Completed orders: {completed}.")

    def cmd_save(self, args) -> None:
        """Save the system state to JSON."""
        path = args[0] if args else self.system.config["state_file"]
        try:
            self.system.save_state(path)
            self.out(f"State saved to {path}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            self.out(f"Could not save state: {exc}")

    def cmd_history(self, args) -> None:
        """Print the command history with 1-based indices."""
        if not self.inputs.command_history:
            self.out("History is empty.")
            return
        for index, entry in enumerate(self.inputs.command_history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, args) -> None:
        """Print the command reference."""
        self.out(HELP_TEXT)

    def cmd_quit(self, args) -> None:
        """Stop the main loop."""
        self.system.stop()
        self.out("Goodbye.")


def main() -> int:
    """Program entry point. Returns the process exit code."""
    config = load_config()
    setup_logging(config)
    system = init_system(config)
    app = Application(system, InputManager(), DisplayManager())
    try:
        app.run()
    except Exception:
        logger.exception("Fatal error; exiting")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
