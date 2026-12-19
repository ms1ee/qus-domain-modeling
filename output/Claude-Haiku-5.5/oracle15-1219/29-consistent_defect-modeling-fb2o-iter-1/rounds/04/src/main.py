"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [optional_config.json]
"""

import logging
import math
import os
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import CommandError, InputManager
from path_planner import PathPlanner
from system import SystemManager

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "state.json"


def handle_start(system: SystemManager, display: DisplayManager,
                 inp: InputManager, planner: PathPlanner, args: List[str]) -> None:
    """Create an order, assign a rider, show the route and run until delivered."""
    res_x, res_y, cus_x, cus_y = inp.read_coordinates(args)
    order, rider, new_rider = system.submit_order(res_x, res_y, cus_x, cus_y)

    print(f"Order #{order.id} created at tick {order.start_time}.")
    print(f"  Restaurant grid point: {order.res_pos}")
    print(f"  Customer grid point:   {order.cus_pos}")
    if new_rider is not None:
        print(f"New rider added: R{new_rider.rider_id} (funds now {system.funds}).")
    else:
        print("No new rider added.")

    if rider is None:
        print("No rider could be assigned (no riders and funds below threshold).")
        print("The order remains pending; use 'tick' to retry recruitment.")
        return

    start = (rider.x, rider.y)
    route_points = planner.build_route(start, [order.res_pos, order.cus_pos])
    distance = planner.path_length(start, route_points)
    eta = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
    print(f"Assigned to rider R{rider.rider_id} at ({rider.x}, {rider.y}), "
          f"speed {rider.speed} units/tick.")
    print(f"Planned route: {distance} units, estimated {eta} ticks "
          "(excluding any queued orders).")
    print(display.render_map(route=[start] + route_points))

    completed = system.run_until_completed(order)
    if completed:
        print(f"Order #{order.id} delivered by R{rider.rider_id}: completed at tick "
              f"{order.completion_time}, time taken {order.time_taken} ticks, "
              f"distance {order.distance:.0f}, efficiency {order.efficiency:.2f} units/tick.")
    else:
        print(f"Order #{order.id} was not completed within "
              f"{system.config['max_ticks_per_order']} ticks.")


def handle_tick(system: SystemManager, inp: InputManager, args: List[str]) -> None:
    """Advance the simulation by the requested number of ticks."""
    count = inp.parse_tick_count(args)
    system.run_ticks(count)
    busy = sum(1 for r in system.riders if not r.is_idle())
    print(f"Advanced {count} tick(s); now at tick {system.current_tick}. "
          f"Riders busy: {busy}/{len(system.riders)}.")


def handle_save(system: SystemManager, args: List[str]) -> None:
    """Persist the system snapshot to JSON."""
    path = args[0] if args else DEFAULT_SAVE_PATH
    try:
        system.save_state(path)
        print(f"State saved to {os.path.abspath(path)}.")
    except OSError as exc:
        print(f"Error: could not save state: {exc}")


def print_banner() -> None:
    """Print the welcome message."""
    print("=" * 60)
    print(" Food Delivery Order Dispatch Simulator")
    print(" Map: 800x800 units (8x8 grid of 100-unit cells)")
    print("=" * 60)
    print("Type 'help' for commands.")


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Command-line arguments; optional first item is a config file path.

    Returns:
        Process exit code.
    """
    argv = list(argv or [])
    logging.basicConfig(
        level=os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    system = SystemManager(argv[0] if argv else None)
    display = DisplayManager(system)
    inp = InputManager()
    planner = PathPlanner()

    print_banner()
    while system.running:
        try:
            raw = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        try:
            line = inp.resolve_line(raw)
            if not line:
                continue
            inp.record(line)
            command, args = inp.parse_command(line)
            if command == "start":
                handle_start(system, display, inp, planner, args)
            elif command == "status":
                print(display.format_status())
            elif command == "orders":
                print(display.format_orders())
            elif command == "riders":
                print(display.format_rider_logs())
            elif command == "map":
                print(display.render_map())
            elif command == "tick":
                handle_tick(system, inp, args)
            elif command == "save":
                handle_save(system, args)
            elif command == "history":
                lines = inp.history_lines()
                print("\n".join(lines) if lines else "No history yet.")
            elif command == "help":
                print(inp.help_text())
            elif command == "quit":
                system.shutdown()
                print("Goodbye.")
        except CommandError as exc:
            print(f"Error: {exc}")
        except Exception:  # keep the session alive on unexpected failures
            logger.exception("Unexpected error while processing command")
            print("Error: an unexpected problem occurred; system state was preserved.")

    system.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
