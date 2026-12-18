"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config_path]``.
"""

import logging
import os
import sys
from typing import List, Optional

import grid
from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from system import init_system, SystemManager

logger = logging.getLogger("dispatch")

MAX_RUN_TICKS = 10000


class Application:
    """Wires the system, display, input and planner together and runs the loop."""

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialize all subsystems.

        Args:
            config_path: Optional JSON configuration file path.
        """
        self.system: SystemManager = init_system(config_path)
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()

    def run(self) -> None:
        """Run the interactive loop until the user quits or input ends."""
        print("Food Delivery Dispatch Simulator (type 'help' for commands)")
        while self.system.is_running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                resolved = self.inputs.resolve(line)
                self.dispatch(resolved)
                self.inputs.record(resolved)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # noqa: BLE001 - keep the loop alive
                logger.exception("unexpected failure")
                print(f"Unexpected error: {exc}. The system state was preserved.")

    def dispatch(self, line: str) -> None:
        """Parse and execute one command line.

        Args:
            line: Resolved command text.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        command, args = InputManager.parse(line)
        handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "run": self.cmd_run,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }
        handlers[command](args)

    def cmd_start(self, args: List[str]) -> None:
        """Create an order, hire a rider if funds allow, and show the route.

        Args:
            args: Four integers, or empty to be prompted interactively.
        """
        if not args:
            args = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: "
            ).split()
        values = InputManager.parse_coordinates(args)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])

        new_rider = self.system.try_hire_rider()
        order = self.system.orders.create_order(restaurant, customer, self.system.simulated_time)
        rider = self.system.orders.assign_order(order)
        if rider is None:
            self.system.orders.remove_order(order)
            print(
                f"No rider available. Funds={self.system.funds}, "
                "hiring requires funds >= threshold."
            )
            return

        route = self.planner.plan_route(rider.position(), [order.res_pos, order.cus_pos], rider.speed)
        rc = (grid.cell_index(order.res_pos[0]), grid.cell_index(order.res_pos[1]))
        cc = (grid.cell_index(order.cus_pos[0]), grid.cell_index(order.cus_pos[1]))
        print(f"Order #{order.id} created.")
        print(f"  Restaurant: input=({values[0]},{values[1]}) grid_cell={rc} center={order.res_pos}")
        print(f"  Customer  : input=({values[2]},{values[3]}) grid_cell={cc} center={order.cus_pos}")
        if new_rider is not None:
            print(f"New rider #{new_rider.rider_id} was recruited (funds now {self.system.funds}).")
        else:
            print("No new rider was recruited.")
        print(
            f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick, "
            f"route distance {route.total_distance:.0f}, ETA ~{route.estimated_ticks} ticks)."
        )
        print(
            self.display.render_route(
                route.waypoints,
                {"R": rider.position(), "S": order.res_pos, "C": order.cus_pos},
            )
        )

    def cmd_status(self, args: List[str]) -> None:
        """Print the system snapshot.

        Args:
            args: Ignored.
        """
        print(
            self.display.format_status(
                self.system.funds,
                self.system.riders,
                self.system.simulated_time,
                len(self.system.orders.active_orders()),
            )
        )
        problems = self.system.check_consistency()
        if problems:
            print("Consistency warnings:")
            for problem in problems:
                print(f"  - {problem}")

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders.

        Args:
            args: Ignored.
        """
        print(self.display.format_orders(self.system.orders.order_list))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log of all riders.

        Args:
            args: Ignored.
        """
        print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        print(self.display.render_grid_map(self.system.riders))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count.
        """
        count = InputManager.parse_tick_count(args)
        for _ in range(count):
            for order in self.system.tick():
                print(
                    f"t={self.system.simulated_time}: order #{order.id} delivered by rider "
                    f"#{order.rider_id} (time taken {order.time_taken} ticks, "
                    f"funds {self.system.funds})"
                )
        print(f"Advanced {count} tick(s). Current time: {self.system.simulated_time}.")

    def cmd_run(self, args: List[str]) -> None:
        """Advance the simulation until all riders are free or a limit is hit.

        Args:
            args: Ignored.
        """
        ticks = 0
        while any(r.orders for r in self.system.riders) and ticks < MAX_RUN_TICKS:
            for order in self.system.tick():
                print(
                    f"t={self.system.simulated_time}: order #{order.id} delivered by rider "
                    f"#{order.rider_id} (time taken {order.time_taken} ticks)"
                )
            ticks += 1
        if ticks >= MAX_RUN_TICKS:
            print(f"Stopped after {MAX_RUN_TICKS} ticks without finishing all orders.")
        else:
            print(f"All orders finished after {ticks} tick(s). Current time: {self.system.simulated_time}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the system state to JSON.

        Args:
            args: Ignored.
        """
        path = self.system.save_state()
        print(f"State saved to {path}")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history.

        Args:
            args: Ignored.
        """
        if not self.inputs.command_history:
            print("History is empty.")
            return
        for index, entry in enumerate(self.inputs.command_history, start=1):
            print(f"{index:>3}  {entry}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference.

        Args:
            args: Ignored.
        """
        print(InputManager.help_text())

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.system.stop()
        print("Goodbye.")


def configure_logging() -> None:
    """Configure logging to stderr; level is taken from ``DISPATCH_LOG_LEVEL``."""
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments (excluding the program name).

    Returns:
        Process exit code.
    """
    configure_logging()
    args = sys.argv[1:] if argv is None else argv
    config_path = args[0] if args else None
    try:
        app = Application(config_path)
    except Exception as exc:  # noqa: BLE001
        logger.exception("failed to initialize system")
        print(f"Initialization failed: {exc}")
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
