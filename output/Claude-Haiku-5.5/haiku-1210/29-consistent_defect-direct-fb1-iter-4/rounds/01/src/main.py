"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import math
import sys
from typing import List, Optional, Tuple

import globalvar
from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from rider import STATE_NAMES
from system import PARAMS, SystemManager, init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer grid coordinates (0-1000).
                            Prompts for the values if none are given.
  status               (st) Show system funds and every rider's status and orders.
  orders               (o)  Show all orders with start time, locations, distance, time and rider.
  riders               (r)  Show the status-change log of every rider.
  map                  (m)  Show the ASCII map with riders and active orders.
  tick [n]             (t)  Advance the simulation by n ticks (default 1).
  save [file]          (w)  Save state to a JSON file (default dispatch_state.json).
  history              (hist) Show command history. '!!' repeats the last command.
  help                 (h)  Show this help.
  quit / exit          (q)  Leave the program."""


class DispatchApp:
    """Interactive command loop tying the system, input and display together.

    Attributes:
        system: The SystemManager instance.
        inputs: The InputManager for command reading.
        display: The DisplayManager for rendering output.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise the system and the interface components.

        Args:
            config_path: Optional JSON configuration file.
        """
        self.system: SystemManager = init_system(config_path)
        self.inputs = InputManager()
        self.display = DisplayManager()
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
        """Run the main command loop until quit or end of input."""
        print("Food Delivery Dispatch System (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            command, args = self.inputs.parse(line)
            if not command:
                continue
            handler = self.handlers.get(command)
            if handler is None:
                print(f"Unknown command '{command}'. Type 'help' for the command list.")
                continue
            try:
                handler(args)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception as exc:  # Error recovery: keep the loop alive.
                logger.exception("unexpected error while running '%s'", command)
                print(f"Unexpected error: {exc}. The system state has been preserved.")
            for issue in self.system.check_consistency():
                print(f"Warning (auto-recovered): {issue}")

    def _estimate(self, rider, order) -> Tuple[List[Tuple[int, int]], int, int]:
        """Estimate the direct route and travel time for a rider and order.

        Returns:
            Tuple of (route nodes, length in units, ticks needed).
        """
        origin = (
            PathPlanner.snap_to_node(rider.x),
            PathPlanner.snap_to_node(rider.y),
        )
        leg_to_restaurant = PathPlanner.find_path(origin, order.res_pos)
        leg_to_customer = PathPlanner.find_path(order.res_pos, order.cus_pos)
        route = leg_to_restaurant + leg_to_customer[1:]
        length = PathPlanner.path_length(route)
        ticks = math.ceil(length / rider.speed) if rider.speed else 0
        return route, length, ticks

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and show the assignment and route map."""
        coords = self.inputs.parse_coordinates(args) if args else self.inputs.prompt_coordinates()
        restaurant = (coords[0], coords[1])
        customer = (coords[2], coords[3])
        order, rider, new_rider = self.system.order_manager.submit_order(restaurant, customer)

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(
            f"  Restaurant: input ({restaurant[0]}, {restaurant[1]}) "
            f"-> grid ({order.res_pos[0]}, {order.res_pos[1]})"
        )
        print(
            f"  Customer:   input ({customer[0]}, {customer[1]}) "
            f"-> grid ({order.cus_pos[0]}, {order.cus_pos[1]})"
        )
        if new_rider:
            added = self.system.riders[-1]
            print(
                f"  New rider added: Rider #{added.rider_id} "
                f"(cost {PARAMS['recruit_cost']}, funds now {self.system.funds})"
            )
        else:
            print("  New rider added: no")

        if rider is None:
            print(
                f"  Order #{order.id} is pending: no rider available "
                f"(funds {self.system.funds}, recruitment needs >= {PARAMS['recruit_threshold']})."
            )
            return

        route, length, ticks = self._estimate(rider, order)
        print(
            f"  Assigned rider: #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick, status {STATE_NAMES.get(rider.state, 'unknown')}"
        )
        print(
            f"  Estimated route: {length} units, about {ticks} tick(s) "
            "(direct route; queued orders not included)"
        )
        print("  Route map:")
        print(self.display.render_map(route=route))

    def cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status())

    def cmd_orders(self, args: List[str]) -> None:
        """Print the order table."""
        print(self.display.render_orders())

    def cmd_riders(self, args: List[str]) -> None:
        """Print every rider's status-change log."""
        print(self.display.render_rider_log())

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map."""
        print(self.display.render_map())

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count '{args[0]}' is not an integer") from None
            if not 1 <= count <= 10000:
                raise ValueError("tick count must be between 1 and 10000")
        for _ in range(count):
            self.system.tick()
        active = sum(len(r.active_orders()) for r in self.system.riders)
        print(
            f"Advanced {count} tick(s). Current tick: {self.system.tick_count}. "
            f"Funds: {self.system.funds}. Active orders: {active}. "
            f"Pending orders: {len(self.system.order_manager.pending)}."
        )

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to a JSON file."""
        path = args[0] if args else "dispatch_state.json"
        try:
            self.system.save(path)
        except OSError as exc:
            print(f"Could not save to '{path}': {exc}")
            return
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        if not self.inputs.history:
            print("No commands entered yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"  {index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command help."""
        print(HELP_TEXT)

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        globalvar.set_value("running", False)
        print("Goodbye.")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator")
    parser.add_argument("--config", default=None, help="JSON file with system parameter overrides")
    parser.add_argument("--log-file", default="dispatch.log", help="log file path")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    try:
        logging.basicConfig(
            filename=args.log_file,
            level=logging.DEBUG if args.debug else logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError as exc:
        print(f"Warning: logging disabled ({exc})")

    try:
        app = DispatchApp(args.config)
    except (OSError, ValueError) as exc:
        print(f"Startup error: {exc}")
        return 1

    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
