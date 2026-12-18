"""Command-line entry point for the Food Delivery Order Dispatch System."""

import argparse
import logging
import sys

import config
import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import estimate_order_route
from system import init_system

logger = logging.getLogger("dispatch.main")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status  (s?)         Show funds, riders and active orders  [alias: st]
  orders  (o)          Show all orders
  riders  (r)          Show every recorded rider status change
  tick [n]  (t)        Advance the simulation by n ticks (default 1)
  map  (m)             Show the ASCII map
  history (hist)       Show command history
  !!                   Repeat the last command
  help  (h, ?)         Show this help
  quit  (q, exit)      Save state and exit"""


def handle_start(system, display, inp, command) -> None:
    """Handle the start command: create, recruit and assign an order."""
    coords = list(command.arguments)
    if len(coords) < 4:
        coords = inp.prompt_coordinates(input, coords)
    res_pos = [coords[0], coords[1]]
    cus_pos = [coords[2], coords[3]]

    order, rider, new_riders = system.submit_order(res_pos, cus_pos)
    print(f"Order #{order.id} created")
    print(f"Restaurant grid center: {order.restaurant_pos}")
    print(f"Customer grid center  : {order.customer_pos}")
    if new_riders:
        ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
        print(f"New rider added: yes ({ids})")
    else:
        print("New rider added: no")

    if rider is None:
        print("No rider available; the order is pending until a rider exists.")
        return

    route = estimate_order_route(rider, order)
    print(f"Assigned rider: #{rider.rider_id} speed={rider.speed} units/tick")
    print(
        f"Estimated route: {route.total_distance:.0f} units, "
        f"about {route.estimated_ticks} tick(s) (excluding queued orders)"
    )
    points = display.render_route_points((rider.x, rider.y), route.waypoints)
    print(display.render_map(points))


def handle_tick(system, command) -> None:
    """Handle the tick command: advance the simulation."""
    for _ in range(command.arguments[0]):
        completed = system.tick()
        for order in completed:
            print(
                f"Tick {system.current_tick}: order #{order.id} delivered "
                f"(time taken {order.time_taken}, distance {order.distance:.0f})"
            )
    problems = system.check_consistency()
    for problem in problems:
        logger.warning("Consistency issue: %s", problem)
        print(f"Warning: {problem}")
    print(f"Now at tick {system.current_tick}.")


def print_banner(system) -> None:
    """Print the welcome banner and initial status."""
    print("=== Food Delivery Order Dispatch System ===")
    print(f"Initial riders: {len(system.riders)}  funds: {system.funds}")
    print("Type 'help' for the list of commands.")


def run(argv=None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default="dispatch_config.json",
                        help="path to a JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        help="logging level (DEBUG, INFO, WARNING, ERROR)")
    parser.add_argument("--no-save", action="store_true",
                        help="do not write the state file on exit")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        import readline  # noqa: F401  (enables history and arrow keys when available)
    except ImportError:
        pass

    settings = config.load_config(args.config)
    system = init_system(settings)
    display = DisplayManager(system)
    inp = InputManager()
    print_banner(system)

    handlers = {
        "status": lambda c: print(display.render_status()),
        "orders": lambda c: print(display.render_orders()),
        "riders": lambda c: print(display.render_riders()),
        "map": lambda c: print(display.render_map()),
        "help": lambda c: print(HELP_TEXT),
        "history": lambda c: print("\n".join(inp.command_history) or "No history."),
        "quit": lambda c: setattr(system, "is_running", False),
    }

    while system.is_running:
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            command = inp.parse(line)
        except ValueError as exc:
            print(f"Error: {exc}")
            continue
        inp.record(line)
        try:
            if command.name == "start":
                handle_start(system, display, inp, command)
            elif command.name == "tick":
                handle_tick(system, command)
            else:
                handlers[command.name](command)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except ValueError as exc:
            print(f"Error: {exc}")
        except Exception:  # keep the simulation alive on unexpected faults
            logger.exception("Unexpected error while running '%s'", command.raw)
            print("Unexpected internal error; system state was kept. See log for details.")

    if not args.no_save:
        try:
            data = {"config": settings, **system.snapshot(),
                    "command_history": inp.command_history}
            config.save_state(settings["state_file"], data)
            print(f"State saved to {settings['state_file']}")
        except OSError as exc:
            print(f"Error: could not save state: {exc}")
    print("Goodbye.")
    return 0


def main() -> None:
    """Program entry point."""
    sys.exit(run())


if __name__ == "__main__":
    main()
