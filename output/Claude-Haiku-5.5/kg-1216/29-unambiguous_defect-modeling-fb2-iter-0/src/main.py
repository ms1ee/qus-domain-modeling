"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--config config.json] [--debug]

The main loop reads commands; each ``tick`` command advances the simulated
clock by one unit (or ``tick n`` by n units), which moves every rider.
"""

import argparse
import logging
import math
import sys
from typing import Dict, List, Optional

import config
import globalvar
import system
from display import DisplayManager
from input_manager import COMMANDS, InputManager
from order import OrderManager
from order_model import UNASSIGNED
from path_planner import PathPlanner
from rider import STATE_NAMES

logger = logging.getLogger("food_dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (n) create order; prompts if no coordinates given
  status               (s) funds, tick and rider states
  orders               (o) details of all orders
  riders               (r) status-change log for all riders
  map                  (m) ASCII map of riders and active orders
  tick [n]             (t) advance the simulation by n ticks (default 1)
  save [path]          write system state to JSON
  history              show command history (use !! or !n to repeat)
  help                 (h) show this message
  quit / exit          (q/x) leave the program
Coordinates are integers in 0-800; they snap to the nearest 100."""


class Simulator:
    """Interactive controller tying together all simulator components.

    Attributes:
        settings: Effective configuration.
        manager: The SystemManager owning funds, riders and clock.
        orders: OrderManager used for order creation and dispatch.
        inputs: InputManager for parsing and history.
        display: DisplayManager for all text output.
    """

    def __init__(self, config_path: str = config.DEFAULT_CONFIG_PATH) -> None:
        """Initialise the system and all helper components.

        Args:
            config_path: Path to the JSON configuration file.
        """
        self.settings = config.load_config(config_path)
        self.manager = system.init_system(self.settings)
        self.orders = OrderManager()
        self.inputs = InputManager()
        self.display = DisplayManager()
        self._handlers: Dict[str, callable] = {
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

    def run(self) -> None:
        """Run the main command loop until the system stops."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while globalvar.get_value("is_running"):
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.manager.stop()
                break
            try:
                line = self.inputs.resolve_and_record(raw)
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # recovery: keep the loop alive
                logger.exception("Unexpected error while executing command")
                print(f"Unexpected error: {exc}. System state preserved.")

    def execute(self, line: str) -> None:
        """Parse and dispatch a single command line.

        Args:
            line: Command text.
        """
        command, args = InputManager.parse_command(line)
        if not command:
            return
        if command not in COMMANDS:
            print(f"Unknown command '{command}'. Type 'help' for commands.")
            return
        self._handlers[command](args)

    def cmd_start(self, args: List[str]) -> None:
        """Create and dispatch an order, showing the assigned route.

        Args:
            args: Optional four coordinates; prompts when empty.
        """
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return
        order = self.orders.create_order(coords)
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant grid point: {order.res_pos} | "
              f"Customer grid point: {order.cus_pos} | "
              f"Input: {tuple(coords)}")

        rider, new_rider = self.orders.dispatch_order(order)
        if rider is None:
            print("No rider could be assigned (no riders and insufficient "
                  "funds or roster full). Order marked as unassigned.")
            return
        print("New rider recruited: " +
              (f"yes (rider #{rider.rider_id})" if new_rider else "no"))
        queued = len(rider.orders) - 1
        print(f"Assigned rider #{rider.rider_id} | speed {rider.speed} "
              f"units/tick | state {STATE_NAMES.get(rider.state)} | "
              f"queued orders ahead: {queued}")

        pickup = PathPlanner.plan_route(rider.position, order.res_pos)
        delivery = PathPlanner.plan_route(order.res_pos, order.cus_pos)
        route = pickup + delivery[1:]
        pickup_len = len(pickup) - 1
        total_len = len(route) - 1
        eta_pickup = math.ceil(pickup_len / rider.speed)
        eta_total = math.ceil(total_len / rider.speed)
        print(self.display.render_map(self.manager.riders,
                                      self.orders.all_orders(), route))
        print(f"Route: pickup {pickup_len} units (~{eta_pickup} ticks), "
              f"delivery {total_len - pickup_len} units; total {total_len} "
              f"units (~{eta_total} ticks). Use 'tick' to advance time.")

    def cmd_status(self, args: List[str]) -> None:
        """Print a snapshot of funds, tick and every rider.

        Args:
            args: Ignored.
        """
        print(self.display.render_status(self.manager.funds,
                                         self.manager.current_tick,
                                         self.manager.riders))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details of all orders.

        Args:
            args: Ignored.
        """
        print(self.display.render_orders(self.orders.all_orders()))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log for all riders.

        Args:
            args: Ignored.
        """
        print(self.display.render_rider_logs(self.manager.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map with riders and active orders.

        Args:
            args: Ignored.
        """
        print(self.display.render_map(self.manager.riders,
                                      self.orders.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation.

        Args:
            args: Optional number of ticks (1-10000).

        Raises:
            ValueError: If the count is not a valid positive integer.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer.") from None
            if not 1 <= count <= 10000:
                raise ValueError("Tick count must be between 1 and 10000.")
        for _ in range(count):
            events = self.manager.tick()
            for rider_id, entry in events:
                order_text = ("" if entry["order_id"] is None
                              else f" order #{entry['order_id']}")
                print(f"[tick {self.manager.current_tick}] rider "
                      f"#{rider_id}: {entry['event']}{order_text}")
        print(f"Clock at tick {self.manager.current_tick}; funds "
              f"{self.manager.funds}.")

    def cmd_save(self, args: List[str]) -> None:
        """Write the system state to a JSON file.

        Args:
            args: Optional file path (default simulation_state.json).
        """
        path = args[0] if args else "simulation_state.json"
        try:
            self.manager.save_state(path)
        except OSError as exc:
            print(f"Could not save state: {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        if not self.inputs.commandHistory:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.commandHistory, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help text.

        Args:
            args: Ignored.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.manager.stop()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Parse arguments, configure logging and run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch "
                                                 "simulator")
    parser.add_argument("--config", default=config.DEFAULT_CONFIG_PATH,
                        help="path to the JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    simulator = Simulator(args.config)
    simulator.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
