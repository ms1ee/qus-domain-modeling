"""Entry point for the food delivery dispatch simulator command-line interface.

Run with ``python src/main.py [config.json]``. Each command is handled in one
iteration of the main loop. Simulated time advances with the ``tick`` command.
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from display import DisplayManager  # noqa: E402
from globalvar import get_value  # noqa: E402
from input_manager import InputManager, parse_int  # noqa: E402
from order import OrderManager  # noqa: E402
from system import STATE_FILE, SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch")

WELCOME = ("Food Delivery Order Dispatch System\n"
           "Type 'help' for the command list.")
MAX_TICKS_PER_COMMAND = 10000


def _setup_logging():
    """Configure file-based logging so the console output stays clean."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def handle_start(args, commands, orders, system, display, out):
    """Create an order and display the assignment result."""
    rx, ry, cx, cy = commands.read_coordinates(args)
    result = orders.submit(rx, ry, cx, cy)
    order = result["order"]
    rider = result["rider"]
    out(f"Order #{order.id} created")
    out(f"  Restaurant: input ({rx},{ry}) -> grid cell {order.res_pos} "
        f"(cell {order.res_pos[0] // 100},{order.res_pos[1] // 100})")
    out(f"  Customer:   input ({cx},{cy}) -> grid cell {order.cus_pos} "
        f"(cell {order.cus_pos[0] // 100},{order.cus_pos[1] // 100})")
    out(f"  New rider recruited: {'yes' if result['new_rider'] else 'no'}")
    if rider is None:
        out("  No rider is available. The order is pending and will be "
            "dispatched when a rider becomes available.")
        return
    out(f"  Assigned to rider #{rider.rider_id} (state: {rider.state_name})")
    out(display.render_route(rider, order, result["route"], result["eta"], rider.speed))


def handle_tick(args, system, orders, out):
    """Advance the simulated clock and dispatch any pending orders."""
    steps = parse_int(args[0], "tick count") if args else 1
    if steps < 1 or steps > MAX_TICKS_PER_COMMAND:
        raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
    system.tick(steps)
    dispatched = orders.dispatch_pending()
    out(f"Advanced {steps} tick(s). Current tick: {get_value('tick', 0)}. "
        f"Funds: {system.funds}. Riders: {len(system.riders)}. "
        f"Pending orders dispatched: {dispatched}.")


def handle_save(args, system, out):
    """Save the system state to a JSON file."""
    path = args[0] if args else STATE_FILE
    saved = system.save_state(path)
    out(f"State saved to {saved}")


def main(argv=None):
    """Run the interactive command loop until the user quits.

    Args:
        argv: Optional list of command-line arguments. The first entry, if
            present, is the configuration file path.
    """
    argv = sys.argv[1:] if argv is None else argv
    _setup_logging()
    init_system(argv[0] if argv else None)

    system = SystemManager()
    orders = OrderManager(system)
    display = DisplayManager()
    commands = InputManager()
    out = print

    out(WELCOME)
    out(display.render_status(system.funds, system.riders, get_value("tick", 0)))

    while get_value("running", True):
        try:
            name, args = commands.read_command()
        except (EOFError, KeyboardInterrupt):
            out("")
            break

        if name == "":
            continue
        if name is None:
            out("Unknown command. Type 'help' for the command list.")
            continue

        try:
            if name == "start":
                handle_start(args, commands, orders, system, display, out)
            elif name == "status":
                out(display.render_status(system.funds, system.riders,
                                          get_value("tick", 0)))
            elif name == "orders":
                out(display.render_orders(orders.all_orders()))
            elif name == "riders":
                out(display.render_riders_log(system.riders))
            elif name == "map":
                out(display.render_map(system.riders, orders.active_orders()))
            elif name == "tick":
                handle_tick(args, system, orders, out)
            elif name == "history":
                commands.show_history()
            elif name == "save":
                handle_save(args, system, out)
            elif name == "help":
                out(commands.help_text())
            elif name == "quit":
                system.stop()
                out("Goodbye.")
        except ValueError as exc:
            logger.warning("Invalid input: %s", exc)
            out(f"Input error: {exc}. Please try again.")
        except Exception as exc:  # Error recovery keeps the session alive.
            logger.exception("Unexpected error while handling '%s'", name)
            out(f"Unexpected error: {exc}. The system state was preserved.")


if __name__ == "__main__":
    main()
