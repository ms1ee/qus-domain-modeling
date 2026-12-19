"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from rider import STATE_NAMES
from system import init_system

HELP_TEXT = """
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)   Place an order: restaurant x y, customer x y (0-1000)
  status               (st)  Show funds, riders and their orders
  orders               (o)   Show all order details
  riders               (r)   Show every rider status change log
  map                  (m)   Show the ASCII map with riders and orders
  tick [n]             (t)   Advance the simulation by n ticks (default 1)
  save [path]          (sv)  Save state to a JSON file
  help                 (h)   Show this help
  quit / exit          (q/e) Leave the program
"""


def handle_start(system, inp, display, args):
    """Handle the 'start' command: create, assign and display an order."""
    coords = inp.parse_coordinates(args) if args else inp.prompt_coordinates()
    rx, ry, cx, cy = coords
    result = system.submit_order((rx, ry), (cx, cy))
    order = result["order"]
    rider = result["rider"]

    print(f"Order #{order.id} accepted.")
    print(f"  Restaurant grid point : ({order.restaurant_x}, {order.restaurant_y})")
    print(f"  Customer grid point   : ({order.customer_x}, {order.customer_y})")
    print(f"  New rider added       : {'yes' if result['new_rider'] else 'no'} "
          f"(funds: {system.funds})")
    if rider is None:
        print("  No rider available; the order stays pending and will be dispatched later.")
        return
    print(f"  Assigned rider        : #{rider.rider_id} at ({rider.x}, {rider.y}), "
          f"status {STATE_NAMES.get(rider.state, '?')}, "
          f"active orders {len(rider.active_orders())}")
    route = result["route"]
    print(f"  Route                 : speed {rider.speed} units/tick, "
          f"distance {max(0, len(route) - 1)} units, "
          f"estimated time {result['eta']} ticks")
    print(display.render_map(riders=[rider], orders=[order], route=route))


def handle_tick(system, inp, args):
    """Handle the 'tick' command: advance the simulation."""
    count = inp.parse_tick_count(args)
    completed_before = sum(len(r.active_orders()) for r in system.riders)
    system.run_ticks(count)
    completed_after = sum(len(r.active_orders()) for r in system.riders)
    print(f"Advanced {count} tick(s). Current time: {system.tick_count}. "
          f"Active orders: {completed_before} -> {completed_after}.")


def handle_save(system, args):
    """Handle the 'save' command."""
    path = args[0] if args else "dispatch_state.json"
    system.save_state(path)
    print(f"State saved to {path}.")


def dispatch(command, args, system, inp, display):
    """Route a parsed command to its handler."""
    if command == "start":
        handle_start(system, inp, display, args)
    elif command == "status":
        print(display.format_status(system))
    elif command == "orders":
        print(display.format_orders(system.order_manager.orders))
    elif command == "riders":
        print(display.format_rider_logs(system.riders))
    elif command == "map":
        print(display.render_map(riders=system.riders,
                                 orders=system.order_manager.pending_orders()
                                 + [o for o in system.order_manager.orders
                                    if o.status not in ("pending", "completed")]))
    elif command == "tick":
        handle_tick(system, inp, args)
    elif command == "save":
        handle_save(system, args)
    elif command == "help":
        print(HELP_TEXT)
    elif command in ("quit", "exit"):
        system.is_running = False
        print("Goodbye.")
    elif command == "unknown":
        print(f"Unknown command '{args[0]}'. Type 'help' for the command list.")
    else:
        pass


def main() -> int:
    """Run the interactive simulator loop.

    Returns:
        Process exit code.
    """
    level = logging.DEBUG if "--debug" in sys.argv else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    logger = logging.getLogger("main")

    system = init_system()
    display = DisplayManager()
    inp = InputManager()

    print("Food Delivery Order Dispatch System")
    print("Type 'help' for commands, 'quit' to exit.")

    while system.is_running:
        try:
            line = inp.read_line("> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        command, args = inp.parse_command(line)
        if not command:
            continue
        try:
            dispatch(command, args, system, inp, display)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:  # keep the simulation alive on unexpected failures
            logger.exception("Unexpected error while handling '%s'", line)
            print(f"Unexpected error: {exc}. System state has been preserved.")

        for issue in system.check_consistency():
            print(f"Warning (auto-repaired): {issue}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
