"""Command-line entry point for the food delivery dispatch simulator.

Run with: ``python src/main.py``
"""

import logging
import os
import sys
from typing import Optional

import config
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from system import SystemManager, init_system


def setup_logging(debug: bool = False) -> None:
    """Configure logging to a file (and stderr when debugging)."""
    handlers = [logging.FileHandler(config.LOG_FILE, encoding="utf-8")]
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def handle_start(system: SystemManager, display: DisplayManager, inputs: InputManager) -> None:
    """Handle the ``start`` command: create, assign and run an order."""
    try:
        rx, ry, cx, cy = inputs.prompt_order_coordinates()
    except ValueError as exc:
        print(f"Input error: {exc}")
        return

    order, rider, added = system.submit_order((rx, ry), (cx, cy))
    print(f"Order #{order.id} created.")
    print(f"Restaurant grid coordinates: {order.restaurant}")
    print(f"Customer grid coordinates  : {order.customer}")
    print("New rider added: " + ("yes" if added else "no"))
    if rider is None:
        print("No rider available (insufficient funds); order is queued.")
    else:
        print(f"Assigned to rider {rider.rider_id}.")

    marks = {r.rider_id: r.trail_total for r in system.riders}
    completed = system.run_until_order_done(order)
    if not completed:
        print("Order was not completed within the simulation limit.")
        return

    assigned = system.find_rider(order.rider_id)
    route = []
    if assigned is not None:
        route = assigned.trail_since(marks.get(assigned.rider_id, 0))
        print(
            f"Rider {assigned.rider_id} speed: {assigned.speed} units/tick | "
            f"distance: {order.distance} units | time taken: {order.time_taken} ticks"
        )
    print(display.map_text(system.riders, [order], route))


def handle_map(system: SystemManager, display: DisplayManager) -> None:
    """Print the map with riders and active orders."""
    active = [o for o in system.order_manager.history if o.status != "completed"]
    print(display.map_text(system.riders, active))


def run(debug: bool = False) -> int:
    """Run the interactive command loop.

    Args:
        debug: Whether to also log to stderr.

    Returns:
        Process exit code.
    """
    setup_logging(debug)
    config.load_config_file(
        os.environ.get("DISPATCH_CONFIG", "dispatch_config.json")
    )
    system = init_system()
    display = DisplayManager()
    inputs = InputManager()

    print("Food Delivery Order Dispatch System")
    print(HELP_TEXT)

    while system.is_running:
        try:
            raw = inputs.read_command()
            command: Optional[str] = inputs.parse_command(raw)
            if not raw:
                continue
            if command is None:
                print(f"Unknown command: '{raw}'. Type 'help' for the command list.")
            elif command == "start":
                handle_start(system, display, inputs)
            elif command == "status":
                print(display.status_text(system))
            elif command == "orders":
                print(display.orders_text(system.order_manager.history))
            elif command == "riders":
                print(display.rider_log_text(system.riders))
            elif command == "map":
                handle_map(system, display)
            elif command == "history":
                print(inputs.history_text())
            elif command == "help":
                print(HELP_TEXT)
            elif command == "quit":
                system.shutdown()
        except KeyboardInterrupt:
            print()
            system.shutdown()
        except Exception as exc:  # Error recovery: report and continue.
            logging.exception("Unexpected error while handling command")
            print(f"An error occurred: {exc}. The system state has been preserved.")

    if system.save_state():
        print(f"System state saved to {config.STATE_FILE}.")
    print("Goodbye.")
    return 0


def main() -> int:
    """Program entry point."""
    debug = "--debug" in sys.argv[1:]
    return run(debug)


if __name__ == "__main__":
    sys.exit(main())
