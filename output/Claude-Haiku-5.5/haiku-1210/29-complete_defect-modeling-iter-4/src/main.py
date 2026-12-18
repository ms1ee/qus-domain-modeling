"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py``. Type ``help`` at the prompt for commands.
"""

import argparse
import logging
import sys
from typing import List, Optional

from config import CONFIG_FILE, get_param, load_config, save_state
from display import DisplayManager
from globalvar import current_tick
from input_manager import InputManager
from order import OrderManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 1000
HISTORY_SHOWN = 20

HELP_TEXT = """Commands (shortcut in brackets):
  start  [s]   Enter restaurant_x restaurant_y customer_x customer_y (0-800)
               Creates an order, recruits a rider if funds >= 300, assigns the
               nearest rider and shows the route map.
  status [st]  Show system funds, riders and their orders.
  orders [o]   Show all orders with start time, locations, distance, time, rider.
  riders [r]   Show every recorded status change of every rider.
  map    [m]   Show the ASCII city map with riders, restaurants and customers.
  tick   [t]   Advance simulated time: 'tick' or 'tick N'.
  save         Save the simulation state to the state file.
  history [h?] Show recent commands.
  help   [?]   Show this help.
  quit   [q]   Save and exit (also: exit)."""


class DispatchApp:
    """Interactive command loop tying all modules together.

    Attributes:
        system: The :class:`system.SystemManager` for this session.
        order_manager: Creates and assigns orders.
        display: Renders maps and reports.
        inputs: Reads and validates commands.
        state_file: Path where the snapshot is written.
    """

    def __init__(self, input_func=input, state_file: Optional[str] = None) -> None:
        """Initialise the system and the command handlers.

        Args:
            input_func: Line reader (injectable for testing).
            state_file: Optional override of the state file path.
        """
        self.system: SystemManager = init_system()
        self.order_manager = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager(input_func)
        self.state_file = state_file or str(get_param("state_file"))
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

    def run(self) -> int:
        """Run the main loop until the user quits.

        Returns:
            Process exit code (0 on normal termination).
        """
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.running_state:
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            if not line:
                continue
            name, args = self.inputs.split_command(line)
            command = self.inputs.resolve_command(name)
            if command is None:
                print(f"Unknown command '{name}'. Type 'help' to list commands.")
                continue
            try:
                self.handlers[command](args)
            except (ValueError, TypeError) as exc:
                print(f"Error: {exc}")
            except Exception:  # keep the simulation alive after unexpected faults
                logger.exception("Unexpected error while running '%s'", command)
                print("An internal error occurred; the system state was preserved.")
        self.persist()
        return 0

    def persist(self) -> None:
        """Write the current snapshot to the state file."""
        if save_state(self.state_file, self.system.snapshot()):
            logger.debug("State saved to %s", self.state_file)
        else:
            print(f"Warning: could not save state to {self.state_file}.")

    def cmd_start(self, args: List[str]) -> None:
        """Handle ``start``: create and assign an order.

        Args:
            args: Four coordinate tokens, or none to be prompted.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        if args:
            if len(args) != 4:
                raise ValueError(
                    "start expects 4 integers: restaurant_x restaurant_y customer_x customer_y"
                )
            tokens = args
        else:
            tokens = self.inputs.read_line(
                "Restaurant x y, then customer x y (0-800), e.g. 100 200 700 600: "
            )
        coords = InputManager.parse_coordinates(tokens)
        order, rider, new_rider = self.order_manager.submit_order(
            (coords[0], coords[1]), (coords[2], coords[3])
        )
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"Restaurant grid centre: ({order.restaurant_x}, {order.restaurant_y})")
        print(f"Customer grid centre  : ({order.customer_x}, {order.customer_y})")
        print(f"Restaurant-to-customer distance: {order.distance} units")
        if new_rider is not None:
            print(f"New rider added: Rider {new_rider.rider_id} (funds now {self.system.funds})")
        else:
            print("No new rider added.")
        if rider is None:
            print("No rider available; the order is pending and will be assigned later.")
            return
        print(
            f"Assigned to Rider {rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick."
        )
        route = PathPlanner().plan_multi(
            rider.position, [order.res_pos, order.cus_pos], speed=rider.speed
        )
        print(
            f"Planned route: distance {route.total_distance} units, "
            f"estimated time {route.estimated_time} ticks."
        )
        print(self.display.render_map(riders=[rider], orders=[order], route_points=route.path_points))

    def cmd_status(self, args: List[str]) -> None:
        """Handle ``status``: print the system snapshot.

        Args:
            args: Unused.
        """
        print(self.display.format_status(self.system, self.system.riders, self.order_manager.orders))
        problems = self.system.check_consistency()
        for problem in problems:
            print(f"Consistency warning: {problem}")

    def cmd_orders(self, args: List[str]) -> None:
        """Handle ``orders``: print all orders.

        Args:
            args: Unused.
        """
        print(self.display.format_orders(self.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Handle ``riders``: print all recorded rider status changes.

        Args:
            args: Unused.
        """
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Handle ``map``: print the ASCII city map.

        Args:
            args: Unused.
        """
        print(
            self.display.render_map(
                riders=self.system.riders,
                orders=self.order_manager.active_orders(),
            )
        )

    def cmd_tick(self, args: List[str]) -> None:
        """Handle ``tick``: advance the simulation.

        Args:
            args: Optional number of ticks (1 to 1000).

        Raises:
            ValueError: If the tick count is invalid.
        """
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer tick count") from None
        if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(steps):
            info = self.system.advance_tick()
            if info["new_rider"] is not None:
                print(f"[tick {info['tick']}] New rider added: Rider {info['new_rider'].rider_id}")
            if info["assigned"]:
                print(f"[tick {info['tick']}] {info['assigned']} pending order(s) assigned")
            if info["completed"]:
                print(f"[tick {info['tick']}] {info['completed']} order(s) delivered")
        print(f"Simulation time: tick {current_tick()}")

    def cmd_save(self, args: List[str]) -> None:
        """Handle ``save``: write the state file.

        Args:
            args: Unused.
        """
        self.persist()
        print(f"State saved to {self.state_file}.")

    def cmd_history(self, args: List[str]) -> None:
        """Handle ``history``: print recent commands.

        Args:
            args: Unused.
        """
        recent = self.inputs.command_history[-HISTORY_SHOWN:]
        if not recent:
            print("No commands entered yet.")
        for index, line in enumerate(recent, start=1):
            print(f"{index:>3}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Handle ``help``: print the command list.

        Args:
            args: Unused.
        """
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Handle ``quit``/``exit``: stop the main loop.

        Args:
            args: Unused.
        """
        self.system.stop()
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=CONFIG_FILE, help="JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    load_config(args.config)
    app = DispatchApp()
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
