"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

Each iteration of the main loop represents one simulated tick: the user's
command is processed, then the system advances by one tick. The ``run N``
command advances N ticks at once.
"""

import logging
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import globalvar  # noqa: E402
from config import load_config  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputError, InputManager  # noqa: E402
from order_model import find_rider_in_registry  # noqa: E402
from path_planner import PathPlanner  # noqa: E402
from system import SystemManager, init_system  # noqa: E402

logger = logging.getLogger("dispatch.main")

DEFAULT_CONFIG_PATH = "dispatch_config.json"
MAX_RUN_TICKS = 10000

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy] [s]  Create an order (restaurant x y, customer x y, 0-1000).
                           Prompts for the values if none are given.
  status [st]              Show system funds, tick, and each rider's state and orders.
  orders [o]               Show all orders with time, distance, and rider.
  riders [r]               Show every rider's status-change log.
  map [m]                  Show the ASCII map with riders and order locations.
  run [N]                  Advance the simulation N ticks (default 1).
  history                  Show command history. Use !! or !N to repeat a command.
  help [h, ?]              Show this help.
  quit [q, exit]           Exit the program."""


def _print_error(message: str) -> None:
    """Print a user-facing error message."""
    print(f"Error: {message}")


def handle_start(args, system: SystemManager, display: DisplayManager, inp: InputManager) -> None:
    """Handle the ``start`` command: create and dispatch an order.

    Args:
        args: Optional inline coordinates.
        system: The system manager.
        display: The display manager.
        inp: The input manager (used for interactive prompts).

    Raises:
        InputError: If the coordinates are invalid.
    """
    coords = InputManager.parse_coordinates(args) if args else inp.prompt_coordinates()
    order, added = system.create_order(coords)
    print(f"Order #{order.id} created.")
    print(f"Restaurant grid coordinates: {order.res_pos}")
    print(f"Customer grid coordinates  : {order.cus_pos}")
    print(f"New rider added            : {'yes' if added else 'no'}")

    rider = find_rider_in_registry(order.rider_id) if order.rider_id is not None else None
    if rider is None:
        print("No rider could be assigned yet (no riders or insufficient funds). "
              "The order is pending.")
        return

    route = PathPlanner.plan_route(rider.position, [order.res_pos, order.cus_pos])
    distance = PathPlanner.route_length(route)
    ticks = PathPlanner.estimate_ticks(distance, rider.speed)
    print(f"Assigned to Rider #{rider.rider_id} (speed {rider.speed} units/tick)")
    print(f"Route distance: {distance} units, estimated time: {ticks} tick(s)")
    print(display.render_map(route=route))


def dispatch_command(
    name: str,
    args,
    system: SystemManager,
    display: DisplayManager,
    inp: InputManager,
) -> None:
    """Route a parsed command to its handler.

    Args:
        name: Canonical command name.
        args: Command arguments.
        system: The system manager.
        display: The display manager.
        inp: The input manager.
    """
    if name == "start":
        handle_start(args, system, display, inp)
    elif name == "status":
        print(display.status_text())
    elif name == "orders":
        print(display.orders_text())
    elif name == "riders":
        print(display.riders_text())
    elif name == "map":
        print(display.render_map())
    elif name == "run":
        count = InputManager.parse_positive_int(args, default=1, maximum=MAX_RUN_TICKS)
        for _ in range(count):
            system.step()
        print(f"Advanced {count} tick(s). Current tick: {system.tick}.")
    elif name == "history":
        print("\n".join(inp.history_lines()))
    elif name == "help":
        print(HELP_TEXT)
    elif name == "quit":
        globalvar.set_value("running", False)
        print("Exiting dispatch simulator. Goodbye.")


def run(argv=None) -> int:
    """Run the interactive simulator.

    Args:
        argv: Optional argument list; ``argv[0]`` may name a JSON config file.

    Returns:
        Process exit code.
    """
    argv = sys.argv[1:] if argv is None else list(argv)
    config_path = argv[0] if argv else DEFAULT_CONFIG_PATH
    config = load_config(config_path)
    logging.basicConfig(
        level=getattr(logging, str(config.get("log_level", "WARNING")).upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    init_system(config)
    system = SystemManager()
    display = DisplayManager()
    inp = InputManager()

    print("Food Delivery Order Dispatch System")
    print("Type 'help' for commands. Each command advances the simulation by one tick.")

    while globalvar.get_value("running", True):
        try:
            line = inp.read_line()
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            break

        if not line:
            continue

        try:
            name, args = InputManager.parse_command(line)
            dispatch_command(name, args, system, display, inp)
        except InputError as exc:
            _print_error(str(exc))
            continue
        except Exception:  # Error recovery: keep the simulation alive.
            logger.exception("Unexpected error while handling '%s'", line)
            _print_error("An internal error occurred; the system state was preserved.")
            continue

        if globalvar.get_value("running", True) and name != "run":
            system.step()

    return 0


if __name__ == "__main__":
    sys.exit(run())
