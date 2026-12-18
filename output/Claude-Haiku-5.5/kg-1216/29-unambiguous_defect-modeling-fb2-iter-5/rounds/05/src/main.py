"""Command-line entry point for the food delivery dispatch simulator.

Usage::

    python main.py [config.json]

Each iteration of the main loop represents one tick of simulated time. A
command is read and executed, then the simulation advances by one tick.
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional

import config as config_module
from input_manager import InputManager
from path_planner import path_length
from rider import IDLE
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")


def handle_start(system: SystemManager, inp: InputManager, args: List[str]) -> None:
    """Create an order from coordinates and report the assignment.

    Args:
        system: The running system manager.
        inp: Input manager used for interactive prompts.
        args: Inline coordinate tokens, or empty to prompt.
    """
    coords = InputManager.parse_coordinates(args) if args else inp.prompt_coordinates()
    restaurant = (coords[0], coords[1])
    customer = (coords[2], coords[3])
    order, rider, is_new = system.submit_order(restaurant, customer)

    route_points = system.path_planner.plan_sequence(
        (rider.x, rider.y), [order.restaurant, order.customer]
    )
    route_len = path_length((rider.x, rider.y), route_points)
    eta = -(-route_len // rider.speed) if rider.speed else 0

    if is_new:
        cost = system.rider_recruitment_cost
        rider_text = f"#{rider.rider_id} (newly recruited, cost {cost}, funds left {system.funds})"
    else:
        rider_text = f"#{rider.rider_id} (existing rider)"

    print(f"Order #{order.id} accepted at tick {order.start_time}.")
    print(f"  Restaurant grid point : {order.restaurant}")
    print(f"  Customer grid point   : {order.customer}")
    print(f"  Assigned rider        : {rider_text}")
    print(f"  Rider speed           : {rider.speed} units/tick")
    print(f"  Route length          : {route_len} units (about {eta} ticks)")
    print(system.display_manager.render_route_map(rider, order))


def handle_tick(system: SystemManager, args: List[str]) -> None:
    """Advance the simulation by one or more ticks.

    Args:
        system: The running system manager.
        args: Optional tick count.

    Raises:
        ValueError: If the count is not a positive integer.
    """
    count = 1
    if args:
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError(f"'{args[0]}' is not an integer") from None
        if not 1 <= count <= 1000:
            raise ValueError("tick count must be between 1 and 1000")
    for _ in range(count):
        system.tick()
    print(f"Advanced {count} tick(s); now at tick {system.current_tick}.")


def dispatch_command(system: SystemManager, inp: InputManager, line: str) -> None:
    """Parse and execute a single command line.

    Args:
        system: The running system manager.
        inp: Input manager holding command history.
        line: Raw command line from the user.

    Raises:
        ValueError: For invalid user input.
    """
    expanded = inp.expand(line)
    command, args = InputManager.parse_command(expanded)
    if not command:
        return
    disp = system.display_manager
    if command == "start":
        handle_start(system, inp, args)
    elif command == "status":
        print(disp.render_status(system.funds, system.riders, system.current_tick))
    elif command == "orders":
        print(disp.render_orders(system.order_manager.orders))
    elif command == "riders":
        print(disp.render_rider_logs(system.riders))
    elif command == "map":
        print(disp.render_map(system.riders, system.order_manager.orders))
    elif command == "tick":
        handle_tick(system, args)
    elif command == "history":
        print(inp.history_text())
    elif command == "help":
        print(InputManager.help_text())
    elif command in ("quit", "exit"):
        system.shutdown()
        print("Goodbye.")
    else:
        raise ValueError(f"unknown command '{command}'. Type 'help' for the list.")


def run(system: SystemManager, inp: InputManager) -> None:
    """Run the main loop until the system stops.

    Args:
        system: The initialised system manager.
        inp: Input manager for reading commands.
    """
    while system.is_running:
        try:
            line = inp.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            system.shutdown()
            break
        try:
            dispatch_command(system, inp, line)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except RuntimeError as exc:
            print(f"Dispatch failed: {exc}")
        except Exception as exc:  # noqa: BLE001 - recover and keep running
            logger.exception("Unexpected error while handling command")
            print(f"Unexpected error: {exc}. System state has been preserved.")
        if system.is_running:
            system.tick()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Command-line arguments excluding the program name.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = sys.argv[1:] if argv is None else argv
    cfg = config_module.load_config(args[0] if args else None)
    system = init_system(cfg)
    inp = InputManager()
    print("Food Delivery Dispatch Simulator")
    print(InputManager.help_text())
    run(system, inp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
