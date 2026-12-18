"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Each iteration of the main loop represents one simulated tick: the entered
command is executed and then every rider advances one step. Use ``tick N``
or ``run`` to advance time faster.
"""

import logging
import os
import sys
from typing import List

import globalvar
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner, manhattan
from rider import STATE_NAMES
from system import SystemManager, get_config, init_system

BANNER = "Food Delivery Order Dispatch System - type 'help' for commands."

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer (0-1000)
  status               (st) Show funds, time, riders and their orders
  orders               (o)  Show all orders with details
  riders               (r)  Show every rider status change log
  map                  (m)  Show the ASCII map with riders and orders
  tick [N]             (t)  Advance the simulation N ticks (default 1)
  run                  (run) Advance until all orders are delivered
  history              (hist) Show command history; '!!' and '!n' re-run
  help                 (h)  Show this help
  quit                 (q)  Save state and exit
Every command iteration advances the simulation by one tick."""

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.json")


class DispatchApp:
    """Interactive application wiring input, system state and display.

    Attributes:
        system: The SystemManager controlling the simulation.
        display: Renderer for status, orders and maps.
        inputs: Command parser and history manager.
        planner: Path planner used for route previews.
    """

    def __init__(self, system: SystemManager) -> None:
        """Create the application.

        Args:
            system: Initialised SystemManager.
        """
        self.system = system
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()
        self.logger = logging.getLogger("dispatch.app")

    def run(self) -> None:
        """Run the main loop until the user quits or input ends."""
        print(BANNER)
        while globalvar.get_value("running"):
            try:
                line = self.inputs.read_command("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                globalvar.set_value("running", False)
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue

            command, args = self.inputs.parse(line)
            try:
                if command is None:
                    print(f"Unknown command '{line}'. Type 'help' for a list.")
                    continue
                if command == "quit":
                    self._quit()
                    break
                if command == "help":
                    print(HELP_TEXT)
                    continue
                if command == "history":
                    self._history()
                    continue
                self._dispatch(command, args)
                self.system.tick()
            except EOFError:
                globalvar.set_value("running", False)
                break
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # noqa: BLE001 - graceful recovery
                self.logger.exception("Command failed")
                print(f"Unexpected error: {exc}. System state preserved.")

    def _dispatch(self, command: str, args: List[str]) -> None:
        """Route a command to its handler.

        Args:
            command: Canonical command name ("" means a plain tick).
            args: Command arguments.
        """
        handlers = {
            "": self._cmd_idle,
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "run": self._cmd_run,
        }
        handlers[command](args)

    def _cmd_idle(self, _args: List[str]) -> None:
        """Handle an empty line by simply letting one tick pass."""

    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, assign it and print the route preview.

        Args:
            args: Optional four coordinates; prompted if missing.
        """
        if len(args) == 4:
            tokens = args
        else:
            tokens = self.inputs.read_coordinates(
                "Enter restaurant x y and customer x y (0-1000): ")
            return self._start_with(tokens)
        self._start_with(tokens)

    def _start_with(self, tokens: List[str]) -> None:
        """Validate coordinates, submit the order and display the result.

        Args:
            tokens: Coordinates as strings or ints (already validated when
                passed from read_coordinates).
        """
        coords = self.inputs.parse_coordinates([str(t) for t in tokens])
        result = self.system.submit_order(*coords)
        order = result["order"]
        rider = result["rider"]
        print(f"Order #{order.id} created.")
        print(f"  Restaurant grid position: {order.res_pos}")
        print(f"  Customer grid position:   {order.cus_pos}")
        if result["new_rider"]:
            print(f"  New rider added: yes (Rider #{result['new_rider_obj'].rider_id})")
        else:
            print("  New rider added: no")
        if rider is None:
            print("  Order is pending: no rider available (insufficient funds).")
            return
        print(f"  Assigned to rider #{rider.rider_id} (state: "
              f"{STATE_NAMES.get(rider.state, 'unknown')}).")

        stops = []
        for o in rider.active_orders():
            stops.extend([o.res_pos, o.cus_pos])
        route = self.planner.route_points(rider.position, stops)
        length = self.planner.route_length(route)
        eta = -(-length // rider.speed)
        print(f"  Speed: {rider.speed} units/tick; estimated route length: {length} "
              f"units; estimated time: {eta} ticks.")
        print(self.display.render_map(orders=[order], riders=[rider], route=route))

    def _cmd_status(self, _args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.funds, self.system.time, self.system.riders))

    def _cmd_orders(self, _args: List[str]) -> None:
        """Print the table of all orders."""
        print(self.display.render_orders(globalvar.get_value("orders")))

    def _cmd_riders(self, _args: List[str]) -> None:
        """Print the status-change history of all riders."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map with riders and active orders."""
        active = [o for o in globalvar.get_value("orders") if o.status != "completed"]
        print(self.display.render_map(orders=active, riders=self.system.riders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by N ticks.

        Args:
            args: Optional tick count (positive integer).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer.") from None
            if count < 1:
                raise InputError("Tick count must be at least 1.")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s). Current time: {self.system.time}.")

    def _cmd_run(self, _args: List[str]) -> None:
        """Advance until all orders are delivered or the safety limit is hit."""
        limit = int(get_config("max_run_ticks") or 10000) if False else 10000
        executed = self.system.run_until_idle(limit)
        if self.system.has_active_orders():
            print(f"Stopped after {executed} ticks with orders still active.")
        else:
            print(f"All orders delivered after {executed} tick(s).")

    def _history(self) -> None:
        """Print the command history with indices."""
        if not self.inputs.history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def _quit(self) -> None:
        """Save state, stop the loop and print a goodbye message."""
        path = get_config("state_file")
        if path and not os.path.isabs(path):
            path = os.path.join(os.path.dirname(CONFIG_PATH), path)
        if self.system.save_state(path):
            print(f"State saved to {path}.")
        globalvar.set_value("running", False)
        print("Goodbye.")


def main() -> int:
    """Initialise the system and run the interactive application.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system(CONFIG_PATH)
    DispatchApp(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
