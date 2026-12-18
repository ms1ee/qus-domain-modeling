"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop reads one command and then advances the
simulation by one tick. Pressing Enter on an empty line only advances time.
"""

import argparse
import logging
import sys

from config import Configuration
from input_manager import InputError
from system import SystemManager, SystemStateError, init_system

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant x y, customer x y, 0-800)
  status  (s)          Show funds and rider states
  orders  (o)          Show all orders
  riders  (r)          Show rider status-change log
  map     (m)          Show the ASCII map with riders and active orders
  wait n  (w)          Advance the simulation by n ticks
  history (hist)       Show previously entered commands
  !!                   Repeat the previous command
  help    (h, ?)       Show this help
  quit    (q), exit (e) Save state and leave the program
Each command advances the simulation by one tick. Empty input = one tick."""

NO_ARGS = ("status", "orders", "riders", "map", "history", "help")


def handle_command(system: SystemManager, command) -> None:
    """Execute a parsed command against the system.

    Args:
        system: The running SystemManager.
        command: The parsed Command.

    Raises:
        InputError: For invalid arguments.
        SystemStateError: If an order cannot be assigned.
        ValueError: If order coordinates are invalid.
    """
    name = command.name
    args = command.arguments
    if name == "":
        return
    if name in ("quit", "exit"):
        system.is_running = False
        return
    if name == "help":
        print(HELP_TEXT)
    elif name == "start":
        if not args:
            coords = system.input_manager.read_coordinates()
        elif len(args) == 4:
            coords = system.input_manager.validate_coordinates(args)
        else:
            raise InputError("start expects 4 integers: restaurant_x restaurant_y customer_x customer_y")
        result = system.submit_order(coords)
        print(f"Order {result['order_id']} accepted.")
        print(f"  Restaurant grid point: {result['restaurant']}")
        print(f"  Customer grid point:   {result['customer']}")
        print(f"  New rider added:       {'yes' if result['new_rider'] else 'no'}")
        print(f"  Assigned rider:        {result['rider_id']}")
        print(f"  Rider speed:           {result['speed']} units/tick")
        print(f"  Estimated time:        {result['estimated_time']} ticks")
        print("Route map:")
        print(result["route_map"])
    elif name == "status":
        print(system.display.format_status(system.funds, system.tick, system.riders))
    elif name == "orders":
        print(system.display.format_orders(system.order_manager.order_list))
    elif name == "riders":
        print(system.display.format_rider_log(system.riders))
    elif name == "map":
        print(system.display.render_map(system.riders, system.order_manager.active_orders()))
    elif name == "wait":
        count = args[0] if args else 1
        if len(args) > 1 or not 1 <= count <= 1000:
            raise InputError("wait expects one integer between 1 and 1000")
        system.run_ticks(count)
        print(f"Advanced {count} tick(s). Current tick: {system.tick}")
    elif name == "history":
        history = system.input_manager.command_history
        if not history:
            print("No commands yet.")
        for index, line in enumerate(history, start=1):
            print(f"{index:>4}  {line}")
    else:
        raise InputError(f"unknown command '{name}'")


def configure_logging(debug: bool) -> None:
    """Send log output to a file so that the console stays clean."""
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None) -> int:
    """Run the interactive dispatch simulator.

    Args:
        argv: Optional list of command-line arguments.

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to the JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    args = parser.parse_args(argv)

    configure_logging(args.debug)
    logger = logging.getLogger("main")
    config = Configuration.load(args.config)
    system = init_system(config)

    print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
    print(HELP_TEXT)
    print(f"Starting funds: {system.funds}")

    while system.is_running:
        try:
            command = system.input_manager.read_command()
            handle_command(system, command)
            if system.is_running:
                system.advance_tick()
        except KeyboardInterrupt:
            print()
            break
        except (InputError, SystemStateError, ValueError) as exc:
            print(f"Error: {exc}")
        except Exception:
            logger.exception("Unexpected error in main loop")
            print("An unexpected error occurred; system state was checked and repaired.")
            system.check_consistency(repair=True)

    try:
        path = system.save_state()
        print(f"State saved to {path}")
    except OSError:
        print("Warning: could not save state.")
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
