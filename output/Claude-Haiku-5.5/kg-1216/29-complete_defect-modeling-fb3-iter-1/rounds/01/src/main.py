"""Entry point and command loop for the food delivery dispatch simulator.

Run with:  python src/main.py [--config path/to/config.json]
"""

import argparse
import logging
import math
import sys
from typing import Callable, Dict, List

import globalvar
import order as order_service
import system
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from path_planner import path_length

logger = logging.getLogger("dispatch")


def _cmd_start(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Create an order, recruit if possible, assign it and show the route map."""
    coords = inp.parse_coordinates(args) if args else inp.parse_coordinates(inp.prompt_coordinates())
    res = (coords[0], coords[1])
    cus = (coords[2], coords[3])
    new_order = order_service.create_order(res, cus)
    added = system.check_recruitment()
    rider = order_service.assign_order(new_order)

    print(f"Order #{new_order.id} created at tick {new_order.start_time}")
    print(f"  Restaurant: input {res} -> grid centre ({new_order.restaurant_x},{new_order.restaurant_y})")
    print(f"  Customer  : input {cus} -> grid centre ({new_order.customer_x},{new_order.customer_y})")
    print(f"  New rider added: {'yes' if added else 'no'}")
    if rider is None:
        print("  No rider available (funds below hire threshold). Order is pending.")
        return
    points = rider.planned_route()
    ticks = math.ceil(path_length(points) / rider.speed) if rider.speed else 0
    print(f"  Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick), "
          f"about {ticks} ticks to the restaurant leg")
    print(disp.render_map(riders=[rider], orders=[new_order], routes=[points]))


def _cmd_status(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Show funds, riders and their orders."""
    issues = system.check_consistency()
    print(disp.render_status(
        funds=int(globalvar.get_value("funds", 0)),
        tick=int(globalvar.get_value("current_tick", 0)),
        riders=globalvar.get_value("riders", []),
        issues=issues,
    ))


def _cmd_orders(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Show all orders."""
    print(disp.render_orders(globalvar.get_value("orders", [])))


def _cmd_riders(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Show the status-change log for every rider."""
    print(disp.render_riders(globalvar.get_value("riders", [])))


def _cmd_map(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Show the ASCII map with riders, open orders and current routes."""
    riders = globalvar.get_value("riders", [])
    orders = globalvar.get_value("orders", [])
    routes = [r.planned_route() for r in riders if r.orders]
    print(disp.render_map(riders=riders, orders=orders, routes=routes))


def _cmd_tick(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Advance the simulation by one or more ticks."""
    count = 1
    if args:
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"tick count '{args[0]}' is not an integer") from None
    if not 1 <= count <= 1000:
        raise ValueError("tick count must be between 1 and 1000")
    for _ in range(count):
        system.tick()
    completed = sum(1 for o in globalvar.get_value("orders", []) if o.status == "completed")
    print(f"Advanced {count} tick(s). Current tick: {globalvar.get_value('current_tick')}. "
          f"Funds: {globalvar.get_value('funds')}. Completed orders: {completed}.")


def _cmd_save(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Persist the simulation state to a JSON file."""
    path = args[0] if args else system.DEFAULT_STATE_FILE
    system.save_state(path)
    print(f"State saved to {path}")


def _cmd_history(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Print the command history."""
    if not inp.commandHistory:
        print("History is empty.")
        return
    for index, entry in enumerate(inp.commandHistory, start=1):
        print(f"  {index:>3}  {entry}")


def _cmd_help(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Print the command help."""
    print(HELP_TEXT)


def _cmd_exit(args: List[str], inp: InputManager, disp: DisplayManager) -> None:
    """Stop the main loop."""
    system.shutdown()


def run(config_path: str = "") -> int:
    """Run the interactive command loop.

    Args:
        config_path: Optional JSON configuration file to load at startup.

    Returns:
        Process exit code.
    """
    system.init_system()
    if config_path:
        system.load_config(config_path)
    system.check_recruitment()

    inp = InputManager()
    disp = DisplayManager()
    handlers: Dict[str, Callable[[List[str], InputManager, DisplayManager], None]] = {
        "start": _cmd_start,
        "status": _cmd_status,
        "orders": _cmd_orders,
        "riders": _cmd_riders,
        "map": _cmd_map,
        "tick": _cmd_tick,
        "save": _cmd_save,
        "history": _cmd_history,
        "help": _cmd_help,
        "quit": _cmd_exit,
        "exit": _cmd_exit,
    }

    print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
    while globalvar.get_value("is_running", False):
        try:
            raw = inp.read_line()
        except (EOFError, KeyboardInterrupt):
            print()
            system.shutdown()
            break
        try:
            command, args = inp.resolve_command(raw)
            if command is None:
                continue
            handlers[command](args, inp, disp)
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception:  # keep the simulator alive on unexpected failures
            logger.exception("Unexpected error while handling command")
            print("Error: an unexpected problem occurred; the system state was preserved.")
    print("Goodbye.")
    return 0


def main(argv: List[str] = None) -> int:
    """Parse command-line arguments and start the simulator."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="", help="Path to a JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity")
    options = parser.parse_args(argv)
    logging.basicConfig(level=getattr(logging, options.log_level),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return run(options.config)


if __name__ == "__main__":
    sys.exit(main())
