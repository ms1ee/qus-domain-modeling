"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import storage
from display import DisplayManager
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)
  status  (s)          Show funds and rider status
  orders  (o)          Show all orders
  riders  (r)          Show every rider status change
  map     (m)          Show the ASCII map
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  save [path]          Save state to JSON (default dispatch_state.json)
  history (hist)       Show command history; !! repeats last, !N repeats entry N
  help    (h, ?)       Show this help
  quit / exit (q, x)   Leave the program"""


class DispatchShell:
    """Interactive command loop that connects input, system and display."""

    def __init__(
        self,
        manager: SystemManager,
        inputs: InputManager,
        display: DisplayManager,
        planner: PathPlanner,
        input_func: Callable[[str], str] = input,
        output: Callable[[str], None] = print,
    ) -> None:
        """Create the shell.

        Args:
            manager: System manager holding all state.
            inputs: Input parser and validator.
            display: Renderer for status and map output.
            planner: Path planner used for route previews.
            input_func: Function used to read lines (injectable).
            output: Function used to print lines (injectable).
        """
        self.manager = manager
        self.inputs = inputs
        self.display = display
        self.planner = planner
        self.input_func = input_func
        self.output = output
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the system stops or input ends."""
        self.output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.manager.is_running:
            try:
                line = self.input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            try:
                command = self.inputs.parse(line)
            except InputError as exc:
                self.output(f"Error: {exc}")
                continue
            if command is None:
                continue
            handler = self.handlers.get(command.name)
            if handler is None:
                self.output(f"Unknown command '{command.name}'. Type 'help'.")
                continue
            try:
                handler(command.arguments)
            except InputError as exc:
                self.output(f"Error: {exc}")
            except Exception:
                logger.exception("Unexpected failure in command '%s'", command.name)
                self.output("An unexpected error occurred; state preserved. Try again.")

    def _prompt_int(self, label: str) -> str:
        """Prompt for one coordinate token."""
        return self.input_func(f"Enter {label} (0-800): ").strip()

    def _cmd_start(self, args: List[str]) -> None:
        """Handle the start command: place an order and show the route."""
        if args:
            tokens = args
        else:
            tokens = [
                self._prompt_int(label)
                for label in ("restaurant x", "restaurant y", "customer x", "customer y")
            ]
        coords = InputManager.parse_coordinates(tokens)
        result = self.manager.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        self.output(f"Restaurant grid cell: {order.restaurant_pos}")
        self.output(f"Customer grid cell: {order.customer_pos}")
        if new_rider is not None:
            self.output(f"New rider added: yes (rider #{new_rider.rider_id})")
        else:
            self.output("New rider added: no")
        if rider is None:
            self.output("No rider available; the order remains pending.")
            return
        self.output(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick)")
        route = self.planner.plan_multi(
            (rider.x, rider.y),
            [order.restaurant_pos, order.customer_pos],
            rider.speed,
        )
        self.output(f"Estimated route time: {route.total_time} ticks")
        self.output(self.display.render_map(riders=[rider], orders=[order], route=route))

    def _cmd_status(self, args: List[str]) -> None:
        """Handle the status command."""
        self.output(self.display.format_status(self.manager))

    def _cmd_orders(self, args: List[str]) -> None:
        """Handle the orders command."""
        self.output(self.display.format_orders(self.manager.orders.all_orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Handle the riders command."""
        self.output(self.display.format_rider_logs(self.manager.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Handle the map command."""
        active = [o for o in self.manager.orders.all_orders if o.status != "completed"]
        self.output(self.display.render_map(riders=self.manager.riders, orders=active))

    def _cmd_tick(self, args: List[str]) -> None:
        """Handle the tick command."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer.")
        if not 1 <= count <= 10000:
            raise InputError("Tick count must be between 1 and 10000.")
        for _ in range(count):
            self.manager.advance_tick()
        self.output(f"Advanced {count} tick(s). Current tick: {self.manager.tick}")

    def _cmd_save(self, args: List[str]) -> None:
        """Handle the save command."""
        path = args[0] if args else "dispatch_state.json"
        try:
            storage.save_state(path, self.manager)
        except OSError as exc:
            raise InputError(f"Could not write '{path}': {exc}")
        self.output(f"State saved to {path}")

    def _cmd_history(self, args: List[str]) -> None:
        """Handle the history command."""
        history = self.inputs.command_history
        if not history:
            self.output("No commands yet.")
            return
        for index, entry in enumerate(history, start=1):
            self.output(f"{index:>4}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Handle the help command."""
        self.output(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Handle the quit and exit commands."""
        self.manager.stop()
        self.output("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    manager = init_system()
    shell = DispatchShell(
        manager=manager,
        inputs=InputManager(),
        display=DisplayManager(),
        planner=PathPlanner(),
    )
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
