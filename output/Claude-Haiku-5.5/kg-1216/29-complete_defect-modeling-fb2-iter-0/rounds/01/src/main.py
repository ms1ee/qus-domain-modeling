"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python main.py [config.json]
"""

import logging
import os
import sys
from typing import List

from input_manager import InputError, InputManager
from system import DEFAULT_STATE_FILE, SystemManager, init_system

DEFAULT_CONFIG_FILE = "config.json"

HELP_TEXT = """Commands:
  start <rx> <ry> <cx> <cy>   Create an order (restaurant and customer, 0-800).
                              Without arguments you are prompted for them.
  status                      System funds, riders and their orders.
  orders                      Details for all orders.
  riders                      Status-change log for all riders.
  map                         ASCII map with riders and active orders.
  tick [n]                    Advance the simulation by n ticks (default 1).
  save [file]                 Save config, riders and orders to JSON.
  history                     Show command history.
  help  (h, ?)                Show this help.
  quit  (q, exit)             Exit the program.
Shortcuts:
  !!   repeat the last command      !n   repeat history entry n
Short aliases: s, st, o, r, m, t"""


def _handle_start(manager: SystemManager, inp: InputManager, args: List[str]) -> None:
    """Handle the ``start`` command."""
    if args:
        restaurant, customer = inp.parse_coordinates(args)
    else:
        restaurant, customer = inp.prompt_coordinates()
    result = manager.start_order(restaurant, customer)
    print(manager.display.render_start_result(result))


def _handle_tick(manager: SystemManager, args: List[str]) -> None:
    """Handle the ``tick`` command."""
    count = InputManager.parse_count(args)
    for _ in range(count):
        manager.tick()
    print(
        f"Advanced {count} tick(s). Current tick: {manager.current_tick}. "
        f"Funds: {manager.funds}. Riders: {len(manager.riders)}."
    )


def _handle_save(manager: SystemManager, args: List[str]) -> None:
    """Handle the ``save`` command."""
    path = args[0] if args else DEFAULT_STATE_FILE
    written = manager.save_state(path)
    print(f"State saved to {written}")


def _handle_history(inp: InputManager) -> None:
    """Handle the ``history`` command."""
    if not inp.command_history:
        print("No commands in history.")
        return
    for index, entry in enumerate(inp.command_history, start=1):
        print(f"{index:>4}  {entry}")


def run_command(manager: SystemManager, inp: InputManager, command: str, args: List[str]) -> None:
    """Dispatch a parsed command to its handler."""
    if not command:
        return
    if command == "start":
        _handle_start(manager, inp, args)
    elif command == "status":
        print(manager.display.render_status(manager))
    elif command == "orders":
        print(manager.display.render_orders(manager.order_manager.orders))
    elif command == "riders":
        print(manager.display.render_rider_log(manager.riders))
    elif command == "map":
        print(manager.display.render_map(manager.riders, manager.order_manager.orders, manager.current_tick))
    elif command == "tick":
        _handle_tick(manager, args)
    elif command == "save":
        _handle_save(manager, args)
    elif command == "history":
        _handle_history(inp)
    elif command == "help":
        print(HELP_TEXT)
    elif command == "quit":
        manager.is_running = False


def _configure_logging() -> None:
    """Configure logging to stderr so that command output stays clean."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: List[str] = None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Optional argument list (excluding the program name).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    _configure_logging()
    if args:
        config_path = args[0]
    elif os.path.exists(DEFAULT_CONFIG_FILE):
        config_path = DEFAULT_CONFIG_FILE
    else:
        config_path = None

    manager = init_system(config_path)
    inp = InputManager()
    logger = logging.getLogger("main")

    print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
    print(f"System funds: {manager.funds}. Riders: {len(manager.riders)}.")

    while manager.is_running:
        try:
            line = inp.read_line()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line.strip():
            continue
        try:
            command, cmd_args = inp.parse_command(line)
            run_command(manager, inp, command, cmd_args)
        except InputError as exc:
            print(f"Input error: {exc}")
        except (TypeError, ValueError) as exc:
            print(f"Invalid input: {exc}")
        except Exception as exc:  # error recovery: keep the session alive
            logger.exception("Command failed")
            print(f"Error: {exc}. The system state is preserved; try again.")

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
