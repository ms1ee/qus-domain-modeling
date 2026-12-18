"""Command-line entry point for the food delivery dispatch simulator.

Each loop iteration processes one command and then advances the simulation
by one tick. Run with ``python src/main.py``.
"""

import logging
import sys
from typing import List

from display import DisplayManager
from input_manager import InputError, InputManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch.main")

BANNER = "Food Delivery Order Dispatch System - simulator"

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant then customer coordinates (0-1000)
  status               (st) Show system funds, riders and their active orders
  orders               (o)  Show all orders with timing and assignment details
  riders               (r)  Show every rider status change log
  map                  (m)  Show the 16x16 ASCII map
  tick [n]             (t)  Advance the simulation by n ticks (default 1)
  history              (hist) Show the command history
  save [file]               Save the system state as JSON (default dispatch_state.json)
  help                 (h)  Show this help
  quit                 (q)  Exit the program (also: exit)
  !!                        Repeat the previous command
Each command advances the simulation by one tick."""


def handle_start(system: SystemManager, display: DisplayManager,
                 inp: InputManager, args: List[str]) -> str:
    """Handle the ``start`` command: create and assign an order.

    Coordinates may be given on the command line or entered at a prompt.
    """
    if args:
        coords = inp.parse_coordinates(args)
    else:
        raw = inp.read_line("Enter restaurant_x restaurant_y customer_x customer_y: ")
        coords = inp.parse_coordinates(raw.replace(",", " ").split())

    result = system.submit_order((coords[0], coords[1]), (coords[2], coords[3]))
    order = result["order"]
    lines = [
        f"Order #{order.id} placed at tick {order.start_time}",
        f"Restaurant grid point : {order.restaurant}",
        f"Customer grid point   : {order.customer}",
        f"Distance              : {order.distance:.1f} units",
        f"New rider added       : {'yes' if result['new_rider'] else 'no'}",
    ]
    rider = result["rider"]
    if rider is None:
        lines.append("Assigned rider        : none available, order is pending")
        return "\n".join(lines)

    lines.append(f"Assigned rider        : #{rider.rider_id} (speed {rider.speed} units/tick)")
    stops = [rider.position, order.restaurant, order.customer]
    planner = system.path_planner
    to_restaurant = planner.estimate_ticks(stops[0], stops[1], rider.speed)
    to_customer = planner.estimate_ticks(stops[1], stops[2], rider.speed)
    lines.append(
        f"Estimated time        : {to_restaurant + to_customer} ticks "
        f"({to_restaurant} to restaurant, {to_customer} to customer)"
    )
    lines.append("Route map:")
    lines.append(display.render_route(system, stops))
    return "\n".join(lines)


def dispatch(command: str, args: List[str], system: SystemManager,
             display: DisplayManager, inp: InputManager) -> str:
    """Execute one canonical command and return its output text."""
    if command == "start":
        return handle_start(system, display, inp, args)
    if command == "status":
        return display.render_status(system)
    if command == "orders":
        return display.render_orders(system.order_manager)
    if command == "riders":
        return display.render_rider_log(system)
    if command == "map":
        return display.render_map(system)
    if command == "tick":
        count = inp.parse_tick_count(args)
        system.run_ticks(count - 1)  # the loop itself adds one more tick
        return f"Advanced {count} tick(s). Current tick: {system.current_tick}"
    if command == "history":
        if not inp.command_history:
            return "No commands in history."
        return "\n".join(f"{i:>4}  {cmd}" for i, cmd in enumerate(inp.command_history, 1))
    if command == "save":
        path = args[0] if args else "dispatch_state.json"
        system.save_state(path)
        return f"State saved to {path}"
    if command == "help":
        return HELP_TEXT
    if command == "quit":
        system.shutdown()
        return "Goodbye."
    raise InputError(f"unsupported command '{command}'")


def run() -> int:
    """Run the interactive command loop.

    Returns:
        Process exit code (0 on normal exit).
    """
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    display = DisplayManager()
    inp = InputManager()

    print(BANNER)
    print(HELP_TEXT)
    while system.running_state:
        try:
            line = inp.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except InputError as exc:
            print(f"Error: {exc}")
            continue
        if not line:
            continue

        try:
            command, args = inp.parse(line)
        except InputError as exc:
            print(f"Error: {exc}")
            continue

        try:
            output = dispatch(command, args, system, display, inp)
        except InputError as exc:
            output = f"Input error: {exc}"
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except Exception:  # error recovery: keep the simulator alive
            logger.exception("unexpected error while running '%s'", line)
            output = "Internal error occurred; the system state has been preserved."

        if output:
            print(output)
        if command != "quit" and system.running_state:
            system.tick()

    system.shutdown()
    print("Simulator stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(run())
