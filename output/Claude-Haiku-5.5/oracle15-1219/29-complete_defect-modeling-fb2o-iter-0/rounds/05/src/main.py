"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]
"""

import logging
import os
import sys

from config import CONFIG, DEFAULT_CONFIG_PATH, load_config
from display import DisplayManager
from input_manager import InputManager, ValidationError
from order_model import STATUS_COMPLETED
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start rx ry cx cy  [s]  Enter restaurant and customer coordinates (0-800).
                          Without arguments you will be prompted.
  status             [st] Funds, riders and their orders.
  orders             [o]  All orders with timing and assignment.
  riders             [r]  Full status-change log for every rider.
  map                [m]  ASCII map of riders and active orders.
  tick [n]           [t]  Advance the simulation by n ticks (default 1).
  history            [hist] Show command history.
  !!  /  !n               Repeat last command / history entry n.
  help               [h]  Show this help.
  quit / exit        [q]  Save state and exit."""


def _rider_for_order(manager, order):
    """Return the rider currently assigned to ``order`` or None."""
    if order.rider_id is None:
        return None
    return manager.get_rider(order.rider_id)


def _route_point(rider):
    """Return the rider's (x, y) if it has been placed, otherwise None."""
    if rider is None or not rider.is_placed:
        return None
    return (rider.x, rider.y)


def handle_start(manager, display, args):
    """Create an order, run the simulation until it is delivered and report.

    Args:
        manager: The SystemManager.
        display: The DisplayManager.
        args: Four integers: restaurant x, y and customer x, y.
    """
    new_riders = manager.recruit_riders()
    order = manager.order_manager.create_order(tuple(args[0:2]),
                                               tuple(args[2:4]))
    manager.order_manager.assign_pending()
    rider = _rider_for_order(manager, order)
    route = []
    point = _route_point(rider)
    if point is not None:
        route.append(point)

    print(f"Order #{order.id} created at tick {order.start_time}.")
    print(f"Restaurant: cell {display.cell_label(*order.res_pos)} "
          f"centre {order.res_pos}")
    print(f"Customer:   cell {display.cell_label(*order.cus_pos)} "
          f"centre {order.cus_pos}")
    if new_riders:
        ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
        print(f"New rider added: yes ({ids})")
    else:
        print("New rider added: no")

    limit = int(CONFIG["max_ticks_per_order"])
    ticks = 0
    while not order.is_completed and ticks < limit:
        manager.tick()
        ticks += 1
        rider = rider or _rider_for_order(manager, order)
        point = _route_point(rider)
        if point is not None:
            route.append(point)

    if rider is None:
        print("Order is still pending: no rider has capacity.")
    else:
        speed = "unset" if rider.speed is None else rider.speed
        print(f"Assigned rider: #{rider.rider_id}, "
              f"speed {speed} units/tick")
    if order.is_completed:
        print(f"Delivered at tick {order.completion_time}; "
              f"time taken {order.time_taken} ticks, "
              f"distance {order.distance} units.")
    else:
        print(f"Order #{order.id} not delivered after {ticks} ticks.")
    print(display.render_map(riders=manager.get_riders(), orders=[order],
                             route=route))


def handle_tick(manager, count):
    """Advance the simulation and report orders completed during the run."""
    for _ in range(count):
        for order in manager.tick():
            print(f"Tick {manager.current_tick}: order #{order.id} delivered "
                  f"by rider #{order.rider_id}.")
    print(f"Now at tick {manager.current_tick}.")


def _dispatch(command, manager, display, inp):
    """Execute a parsed command.

    Returns:
        False when the program should exit, otherwise True.
    """
    name = command.name
    if name == "start":
        args = command.arguments or inp.prompt_coordinates()
        handle_start(manager, display, args)
    elif name == "status":
        print(display.render_status(manager))
    elif name == "orders":
        print(display.render_orders(manager.order_manager.get_all_orders()))
    elif name == "riders":
        print(display.render_rider_log(manager.get_riders()))
    elif name == "map":
        active = [o for o in manager.order_manager.get_all_orders()
                  if o.status != STATUS_COMPLETED]
        print(display.render_map(riders=manager.get_riders(), orders=active))
    elif name == "tick":
        handle_tick(manager, command.arguments[0])
    elif name == "history":
        for index, entry in enumerate(inp.command_history, start=1):
            print(f"{index:>4}  {entry}")
        if not inp.command_history:
            print("No commands in history.")
    elif name == "help":
        print(HELP_TEXT)
    elif name in ("quit", "exit"):
        manager.shutdown()
        return False
    return True


def run(argv=None):
    """Run the interactive simulator loop.

    Args:
        argv: Optional list of command-line arguments; the first entry may
            name a JSON configuration file.

    Returns:
        Process exit code.
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    argv = list(argv or [])
    config_path = argv[0] if argv else DEFAULT_CONFIG_PATH
    load_config(config_path)

    manager = init_system()
    display = DisplayManager()
    inp = InputManager()

    print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
    print("Type 'help' for commands.")
    keep_running = True
    while keep_running and manager.is_running:
        try:
            line = inp.read_line("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except ValidationError as exc:
            print(f"Error: {exc}")
            continue
        if not line:
            continue
        try:
            command = inp.parse(line)
            keep_running = _dispatch(command, manager, display, inp)
        except ValidationError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # keep the simulator alive on any failure
            logger.exception("Unexpected error handling '%s'", line)
            print(f"Unexpected error: {exc}. State preserved; try again.")

    state_file = CONFIG["state_file"]
    try:
        manager.save_state(state_file)
        print(f"State saved to {os.path.abspath(state_file)}.")
    except OSError as exc:
        print(f"Warning: could not save state: {exc}")
    print("Goodbye.")
    return 0


def main():
    """Program entry point."""
    sys.exit(run(sys.argv[1:]))


if __name__ == "__main__":
    main()
