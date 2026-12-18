"""Command-line entry point for the food delivery dispatch simulator.

Each iteration of the main loop processes one command and then advances the
simulation by one tick.

Usage:
    python main.py [--config path/to/config.json] [--debug]
"""

import logging
import sys
from typing import List, Optional

import system
from display import DisplayManager
from input_manager import InputError, InputManager
from system import SystemManager

logger = logging.getLogger("dispatch.main")

DEFAULT_STATE_FILE = "dispatch_state.json"

WELCOME = "Food Delivery Order Dispatch System - simulator"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant and customer coordinates 0-1000)
  status   (st)        Show funds, riders and their orders
  orders   (o)         Show all orders
  riders   (r)         Show every rider status change log
  map      (m)         Show the ASCII map with riders and active orders
  tick [n] (t)         Advance the simulation by n ticks (default 1)
  check    (c)         Run system consistency checks
  save [file]          Save state to JSON (default dispatch_state.json)
  load [file]          Load state from JSON
  history  (hi)        Show command history
  !! / !n              Repeat the last command / command number n
  help     (h, ?)      Show this help
  quit     (q, exit)   Exit the program
"""


def _cmd_start(manager: SystemManager, inputs: InputManager,
               display: DisplayManager, args: List[str]) -> None:
    """Handle the 'start' command: create and dispatch an order."""
    coords = inputs.parse_coordinates(args) if args else inputs.prompt_coordinates()
    if coords is None:
        print("Order cancelled.")
        return
    rx, ry, cx, cy = coords
    result = manager.submit_order(rx, ry, cx, cy)
    order = result["order"]
    rider = result["rider"]
    print(display.format_order_result(order, rider, result["new_rider_added"]))
    if rider is not None:
        print(display.format_route(rider, order))
    else:
        print("Order is pending: no rider is available and funds are too low to recruit.")


def _cmd_status(manager: SystemManager, inputs: InputManager,
                display: DisplayManager, args: List[str]) -> None:
    """Handle the 'status' command."""
    print(display.format_status(manager.funds, manager.riders, len(manager.pending_orders)))


def _cmd_orders(manager: SystemManager, inputs: InputManager,
                display: DisplayManager, args: List[str]) -> None:
    """Handle the 'orders' command."""
    print(display.format_orders(manager.orders))


def _cmd_riders(manager: SystemManager, inputs: InputManager,
                display: DisplayManager, args: List[str]) -> None:
    """Handle the 'riders' command."""
    print(display.format_rider_logs(manager.riders))


def _cmd_map(manager: SystemManager, inputs: InputManager,
             display: DisplayManager, args: List[str]) -> None:
    """Handle the 'map' command."""
    active = [o for o in manager.orders if o.status != "completed"]
    print(display.render_map(riders=manager.riders, orders=active))
    print(f"Legend: {display_legend()}")


def display_legend() -> str:
    """Return the map legend text."""
    from display import MAP_LEGEND
    return MAP_LEGEND


def _cmd_tick(manager: SystemManager, inputs: InputManager,
              display: DisplayManager, args: List[str]) -> None:
    """Handle the 'tick [n]' command."""
    count = 1
    if args:
        try:
            count = int(args[0])
        except ValueError:
            raise InputError(f"'{args[0]}' is not a valid tick count") from None
        if not 1 <= count <= 1000:
            raise InputError("tick count must be between 1 and 1000")
    for _ in range(count):
        manager.step()
    print(f"Advanced {count} tick(s). Current time: {manager.tick}")


def _cmd_check(manager: SystemManager, inputs: InputManager,
               display: DisplayManager, args: List[str]) -> None:
    """Handle the 'check' command."""
    issues = manager.check_consistency()
    if not issues:
        print("System state is consistent.")
    else:
        print("Consistency issues found:")
        for issue in issues:
            print(f"  - {issue}")


def _cmd_save(manager: SystemManager, inputs: InputManager,
              display: DisplayManager, args: List[str]) -> None:
    """Handle the 'save [file]' command."""
    path = args[0] if args else DEFAULT_STATE_FILE
    manager.save_state(path)
    print(f"State saved to {path}.")


def _cmd_load(manager: SystemManager, inputs: InputManager,
              display: DisplayManager, args: List[str]) -> None:
    """Handle the 'load [file]' command."""
    path = args[0] if args else DEFAULT_STATE_FILE
    try:
        manager.load_state(path)
        print(f"State loaded from {path}.")
    except (OSError, ValueError, KeyError) as exc:
        print(f"Error: could not load {path}: {exc}")


def _cmd_history(manager: SystemManager, inputs: InputManager,
                 display: DisplayManager, args: List[str]) -> None:
    """Handle the 'history' command."""
    if not inputs.history:
        print("History is empty.")
        return
    for index, entry in enumerate(inputs.history, start=1):
        print(f"  {index:>3}: {entry}")


def _cmd_help(manager: SystemManager, inputs: InputManager,
              display: DisplayManager, args: List[str]) -> None:
    """Handle the 'help' command."""
    print(HELP_TEXT)


HANDLERS = {
    "start": _cmd_start,
    "status": _cmd_status,
    "orders": _cmd_orders,
    "riders": _cmd_riders,
    "map": _cmd_map,
    "tick": _cmd_tick,
    "check": _cmd_check,
    "save": _cmd_save,
    "load": _cmd_load,
    "history": _cmd_history,
    "help": _cmd_help,
}


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulator loop.

    Args:
        argv: Command-line arguments (defaults to sys.argv[1:]).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = None
    if "--config" in args:
        index = args.index("--config")
        if index + 1 < len(args):
            config_path = args[index + 1]
    debug = "--debug" in args
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    manager = system.init_system(config_path)
    inputs = InputManager()
    display = DisplayManager()
    print(WELCOME)
    print(HELP_TEXT)

    while manager.running:
        try:
            line = inputs.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        command, cmd_args = "", []
        try:
            command, cmd_args = inputs.parse_command(line)
        except InputError as exc:
            print(f"Error: {exc}")

        if command == "quit":
            break

        if command:
            handler = HANDLERS[command]
            try:
                handler(manager, inputs, display, cmd_args)
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the simulator alive
                logger.exception("command %s failed", command)
                print("Internal error while running the command; system state preserved.")

        try:
            manager.step()
        except Exception:  # noqa: BLE001
            logger.exception("tick failed")
            print("Internal error during simulation tick; continuing.")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
