"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop reads one command, executes it, and then
advances the simulation by one tick. ``tick n`` advances n additional ticks.
"""

import logging
import os
import sys
from typing import Callable, List, Optional

from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from system import init_system

LOGGER = logging.getLogger("dispatch")

DEFAULT_STATE_PATH = "dispatch_state.json"

WELCOME = ("Food Delivery Dispatch Simulator. Type 'help' for commands. "
           "Every command advances the simulation by one tick.")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant then customer, 0-800).
                           Prompts for values when none are given.
  status [st]              Show funds, riders, their state and order list.
  orders [o]               Show details of every order.
  riders [r]               Show every recorded rider status change.
  map [m]                  Show the ASCII map with riders and orders.
  tick [n] [t]             Advance n extra ticks (default 1).
  save [path] [w]          Save state as JSON (default dispatch_state.json).
  history [hist]           List previous commands.
  !! / !n                  Repeat the last command / command number n.
  help [h, ?]              Show this help.
  quit [q] / exit [x]      Leave the simulator.
"""


class DispatchApp:
    """Ties together the system, displays, input handling and command loop."""

    def __init__(self, input_func: Callable[[str], str] = input,
                 output: Callable[[str], None] = print,
                 state_path: str = DEFAULT_STATE_PATH) -> None:
        """Create the application and initialise the system state.

        Args:
            input_func: Function used to read user input.
            output: Function used to print output.
            state_path: Default file used by the save command.
        """
        self.input_func = input_func
        self.output = output
        self.state_path = state_path
        self.system = init_system()
        self.display = DisplayManager(self.system)
        self.inputs = InputManager()
        self.planner = PathPlanner()

    def run(self) -> int:
        """Run the main loop until the user quits or input ends.

        Returns:
            Process exit code (0 for normal termination).
        """
        self.output(WELCOME)
        while self.system.is_running:
            try:
                raw = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                break
            try:
                line = self.inputs.resolve(raw)
                if line is None:
                    continue
                name, args = self.inputs.parse(line)
            except ValueError as exc:
                self.output(f"Error: {exc}")
                continue

            if name in ("quit", "exit"):
                self.system.stop()
                break
            try:
                self._execute(name, args)
            except (EOFError, KeyboardInterrupt):
                break
            self.system.tick()
        self.output("Simulation stopped.")
        return 0

    def _execute(self, name: str, args: List[str]) -> None:
        """Dispatch a parsed command to its handler and report errors.

        Args:
            name: Canonical command name.
            args: Arguments after the command word.
        """
        handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
        }
        handler = handlers.get(name)
        if handler is None:
            self.output(f"Error: command '{name}' is not available.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self.output(f"Error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:  # noqa: BLE001 - keep the simulator alive
            LOGGER.exception("Unexpected failure in command '%s'", name)
            self.output("Unexpected internal error; the system state was preserved.")

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, recruit if needed, assign it and show its route."""
        if args:
            coordinates = self.inputs.parse_coordinates(args)
        else:
            coordinates = self.inputs.prompt_coordinates(self.input_func, self.output)
            if coordinates is None:
                self.output("Order entry cancelled.")
                return

        manager = self.system.order_manager
        order = manager.create_order(coordinates)
        self.output(f"Order #{order.id} created.")
        self.output(f"Restaurant grid point: {order.res_pos}  "
                    f"Customer grid point: {order.cus_pos}")

        new_rider = self.system.maybe_recruit(len(manager.pending_orders()))
        if new_rider is not None:
            self.output(f"New rider added: Rider #{new_rider.rider_id} "
                        f"(cost 500, funds now {self.system.funds}).")

        assignments = manager.assign_pending()
        rider = next((r for o, r in assignments if o is order), None)
        if rider is None:
            self.output(f"No rider available; order #{order.id} stays pending "
                        f"(funds: {self.system.funds}).")
            return

        distance = rider.distance_to(*order.res_pos)
        self.output(f"Assigned to Rider #{rider.rider_id} "
                    f"(distance to restaurant: {distance:.1f}).")
        route = self.planner.plan_route(rider.position, order.res_pos, order.cus_pos)
        length = self.planner.route_length(route)
        ticks = self.planner.estimate_ticks(length, rider.speed)
        self.output("Route map (rider -> restaurant -> customer):")
        self.output(self.display.render_map(route=route))
        self.output(f"Speed: {rider.speed} units/tick | Route length: {length:.0f} units | "
                    f"Estimated time: {ticks} ticks")

    def _cmd_status(self, args: List[str]) -> None:
        """Show the status snapshot."""
        self.output(self.display.format_status())

    def _cmd_orders(self, args: List[str]) -> None:
        """Show all order details."""
        self.output(self.display.format_orders())

    def _cmd_riders(self, args: List[str]) -> None:
        """Show every rider status change."""
        self.output(self.display.format_rider_logs())

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map."""
        self.output(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by extra ticks."""
        count = self.inputs.parse_tick_count(args)
        for _ in range(count):
            self.system.tick()
        self.output(f"Advanced {count} extra tick(s); now at tick {self.system.current_tick}.")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else self.state_path
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not save state to '{path}': {exc}")
        self.output(f"State saved to {path}.")

    def _cmd_history(self, args: List[str]) -> None:
        """List previously executed commands."""
        if not self.inputs.command_history:
            self.output("No commands in history.")
            return
        for index, line in enumerate(self.inputs.command_history, start=1):
            self.output(f"{index:>4}  {line}")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the command help."""
        self.output(HELP_TEXT)


def configure_logging() -> None:
    """Configure stderr logging; level comes from DISPATCH_LOG_LEVEL."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Unused command-line arguments (reserved for future options).

    Returns:
        Process exit code.
    """
    configure_logging()
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
