"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py
"""

import logging
import math
import sys
from typing import List

import globalvar
import system
from display import DisplayManager
from input_manager import InputManager
from rider import SPEED_FALLBACK if False else RIDER_SPEED  # noqa: F401
from system import SystemManager

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-1000)
  status               Show system funds and every rider's state
  orders               Show details of all orders
  riders               Show every rider status-change record
  map                  Show the ASCII map with riders and orders
  tick [n]             Advance the simulation by n ticks (default 1)
  history              Show command history
  help                 Show this help
  quit / exit / q      Leave the program
  !!                   Repeat the previous command"""


def _estimate_ticks(rider, order) -> int:
    """Estimate ticks needed for a rider to finish this order."""
    to_restaurant = abs(rider.x - order.res_pos[0]) + abs(rider.y - order.res_pos[1])
    to_customer = abs(order.res_pos[0] - order.cus_pos[0]) + abs(
        order.res_pos[1] - order.cus_pos[1])
    speed = max(1, rider.speed)
    return math.ceil(to_restaurant / speed) + math.ceil(to_customer / speed)


def _cmd_start(manager: SystemManager, display: DisplayManager,
               inputs: InputManager, args: List[str]) -> str:
    """Handle the 'start' command: create and dispatch an order."""
    tokens = args
    if not tokens:
        prompt = "Enter restaurant_x restaurant_y customer_x customer_y: "
        tokens = input(prompt).split()
    coords = InputManager.parse_coordinates(tokens)
    res_pos = coords[0:2]
    cus_pos = coords[2:4]
    order, rider, recruited = manager.submit_order(res_pos, cus_pos)

    lines = [
        f"Order #{order.id} created at tick {order.start_time}.",
        f"  Restaurant grid point: ({order.res_pos[0]}, {order.res_pos[1]})",
        f"  Customer grid point:   ({order.cus_pos[0]}, {order.cus_pos[1]})",
    ]
    if recruited:
        lines.append(f"New rider recruited (cost 500). Funds: {manager.funds}")
    if rider is None:
        lines.append("No rider available; the order is pending until one is recruited.")
    else:
        lines.append(
            f"Assigned to rider #{rider.rider_id} at ({rider.x}, {rider.y}), "
            f"speed {rider.speed} units/tick, "
            f"estimated {_estimate_ticks(rider, order)} ticks."
        )
    lines.append(display.render_map(manager.riders, manager.orders))
    return "\n".join(lines)


def _cmd_tick(manager: SystemManager, args: List[str]) -> str:
    """Handle the 'tick' command."""
    count = 1
    if args:
        try:
            count = int(args[0])
        except ValueError:
            raise ValueError("tick count must be an integer") from None
        if count < 1:
            raise ValueError("tick count must be at least 1")
    manager.tick(count)
    return f"Advanced {count} tick(s). Simulated time: {manager.simulated_time}"


def dispatch_command(manager: SystemManager, display: DisplayManager,
                     inputs: InputManager, cmd: str, args: List[str]) -> str:
    """Route a parsed command to its handler and return the output text."""
    if cmd == "start":
        return _cmd_start(manager, display, inputs, args)
    if cmd == "status":
        return display.format_status(manager.funds, manager.riders)
    if cmd == "orders":
        return display.format_orders(manager.orders)
    if cmd == "riders":
        return display.format_rider_logs(manager.riders)
    if cmd == "map":
        return display.render_map(manager.riders, manager.orders)
    if cmd == "tick":
        return _cmd_tick(manager, args)
    if cmd == "history":
        if not inputs.command_history:
            return "No history."
        return "\n".join(f"{i + 1}: {c}" for i, c in enumerate(inputs.command_history))
    if cmd == "help":
        return HELP_TEXT
    if cmd in ("quit", "exit"):
        manager.stop()
        return "Goodbye."
    raise ValueError(f"unhandled command '{cmd}'")


def main() -> int:
    """Run the interactive simulation loop until the user quits."""
    logging.basicConfig(level=logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    system.init_system()
    manager = SystemManager()
    display = DisplayManager()
    inputs = InputManager()
    print("Food Delivery Dispatch Simulator. Type 'help' for commands.")

    while manager.is_running():
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            parsed = inputs.parse(line)
            if parsed is None:
                continue
            cmd, args = parsed
            print(dispatch_command(manager, display, inputs, cmd, args))
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # error recovery keeps the loop alive
            logging.getLogger(__name__).exception("unexpected failure")
            print(f"Unexpected error ({exc}); system state preserved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
