"""Command-line entry point for the food delivery dispatch simulator.

Run from the project root with:
    python src/main.py [--config path/to/config.json]

Commands:
    start [rx ry cx cy]  Create an order (restaurant then customer coordinates)
    tick [n]             Advance the simulation by n ticks (default 1)
    status               Show funds, riders and their order lists
    orders               Show details for all orders
    riders               Show every recorded rider status change
    map                  Show the ASCII map with riders and orders
    save [path]          Save state to a JSON file
    history              Show command history
    help                 Show this help
    quit / exit          Leave the program
"""

import logging
import sys
from typing import List, Optional

from display import DisplayManager
from globalvar import get_value
from input_manager import InputManager
from order_model import Order
from path_planner import PathPlanner
from system import SystemManager, init_system, load_config

logger = logging.getLogger("dispatch")

BANNER = """Food Delivery Order Dispatch System
Type 'help' for commands. Shortcuts: s=start t=tick st=status o=orders r=riders m=map q=quit"""

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant, then customer; range 0-800)
  tick [n]             Advance simulation by n ticks (default 1)
  status               System funds, riders, and their order lists
  orders               Details of all orders
  riders               All rider status changes (time, location, order)
  map                  ASCII map of riders and orders
  save [path]          Save state to JSON (default dispatch_state.json)
  history              Show command history ('!!' repeats the last command)
  help                 Show this help
  quit / exit          Exit the program"""


def _find_rider(system: SystemManager, rider_id: int):
    """Return the rider with the given ID, or None."""
    for rider in system.riders:
        if rider.rider_id == rider_id:
            return rider
    return None


def cmd_start(args: List[str], system: SystemManager, inp: InputManager,
              disp: DisplayManager, planner: PathPlanner) -> None:
    """Handle the 'start' command: create and assign an order."""
    if args:
        coords = inp.parse_coordinates(args)
    else:
        coords = inp.read_order_coordinates()
        if coords is None:
            print("Order cancelled.")
            return

    restaurant = (coords[0], coords[1])
    customer = (coords[2], coords[3])
    order, created = system.submit_order(restaurant, customer)

    print(f"Order #{order.id} created at {order.start_time}.")
    print(f"Restaurant grid location: ({order.restaurant_x}, {order.restaurant_y})")
    print(f"Customer grid location:   ({order.customer_x}, {order.customer_y})")
    if created:
        print(f"New rider(s) added: {', '.join('#' + str(r.rider_id) for r in created)} "
              f"(cost {len(created) * 500}, funds now {system.funds}).")
    else:
        print("No new rider added.")

    if order.rider_id is None:
        print("Order is pending: no rider is available yet.")
        return

    rider = _find_rider(system, order.rider_id)
    print(f"Assigned to rider #{order.rider_id} at ({rider.x}, {rider.y}).")
    route = planner.plan_route(rider.position, order.restaurant, order.customer)
    ticks = planner.estimate_ticks(route, rider.speed)
    print(f"Speed: {rider.speed} units/tick; estimated time: {ticks} ticks "
          f"({len(route) - 1} units).")
    print(disp.render_map(system.riders, system.order_manager.orders, route=route))


def cmd_tick(args: List[str], system: SystemManager) -> None:
    """Handle the 'tick' command: advance the simulation."""
    count = 1
    if args:
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"Tick count must be an integer, got '{args[0]}'.") from None
        if not 1 <= count <= 10000:
            raise ValueError("Tick count must be between 1 and 10000.")
    for _ in range(count):
        for issue in system.tick():
            print(f"WARNING: {issue}")
    print(f"Advanced {count} tick(s). Simulated time: {system.simulated_time}.")


def cmd_status(system: SystemManager, disp: DisplayManager) -> None:
    """Handle the 'status' command."""
    print(disp.render_status(system.funds, system.simulated_time, system.riders,
                             len(system.pending_orders)))


def cmd_orders(system: SystemManager, disp: DisplayManager) -> None:
    """Handle the 'orders' command."""
    print(disp.render_orders(system.order_manager.orders))


def cmd_riders(system: SystemManager, disp: DisplayManager) -> None:
    """Handle the 'riders' command."""
    print(disp.render_rider_log(system.riders))


def cmd_map(system: SystemManager, disp: DisplayManager) -> None:
    """Handle the 'map' command."""
    active: List[Order] = [o for o in system.order_manager.orders if o.status != "completed"]
    print(disp.render_map(system.riders, active))


def cmd_save(args: List[str], system: SystemManager) -> None:
    """Handle the 'save' command."""
    path = args[0] if args else "dispatch_state.json"
    system.save_state(path)
    print(f"State saved to {path}.")


def parse_args(argv: List[str]) -> Optional[str]:
    """Extract the optional --config path from command-line arguments."""
    if "--config" in argv:
        idx = argv.index("--config")
        if idx + 1 < len(argv):
            return argv[idx + 1]
        raise ValueError("--config requires a file path.")
    return None


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    argv = sys.argv[1:] if argv is None else argv
    try:
        config_path = parse_args(argv)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    system = init_system()
    if config_path:
        try:
            load_config(config_path)
            print(f"Configuration loaded from {config_path}.")
        except (OSError, ValueError) as exc:
            print(f"Warning: could not load configuration: {exc}. Using defaults.")

    inp = InputManager()
    disp = DisplayManager()
    planner = PathPlanner()
    print(BANNER)

    while system.is_running:
        try:
            raw = inp.read_command()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except ValueError as exc:
            print(f"Error: {exc}")
            continue

        name, args = inp.resolve(raw)
        if not name:
            continue
        try:
            if name == "start":
                cmd_start(args, system, inp, disp, planner)
            elif name == "tick":
                cmd_tick(args, system)
            elif name == "status":
                cmd_status(system, disp)
            elif name == "orders":
                cmd_orders(system, disp)
            elif name == "riders":
                cmd_riders(system, disp)
            elif name == "map":
                cmd_map(system, disp)
            elif name == "save":
                cmd_save(args, system)
            elif name == "history":
                for idx, item in enumerate(inp.command_history, 1):
                    print(f"{idx:>4}  {item}")
            elif name == "help":
                print(HELP_TEXT)
            elif name in ("quit", "exit"):
                system.stop()
                print("Goodbye.")
            else:
                print(f"Unknown command '{name}'. Type 'help' for a list of commands.")
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # error recovery: keep the simulation alive
            logger.exception("Unexpected error while running command '%s'", name)
            print(f"Unexpected error: {exc}. State was preserved; you may continue.")
            system.check_consistency()

    return 0


if __name__ == "__main__":
    sys.exit(main())
