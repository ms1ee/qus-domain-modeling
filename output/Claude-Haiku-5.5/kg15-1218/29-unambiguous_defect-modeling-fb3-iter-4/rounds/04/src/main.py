"""Command-line entry point for the food delivery dispatch simulator."""

from __future__ import annotations

import logging
import sys
from typing import Sequence

from display import DisplayManager
from input_manager import InputError, InputManager
from system import DEFAULT_STATE_PATH, SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICKS_PER_COMMAND = 10000

BANNER = """\
=====================================================
 Food Delivery Order Dispatch System (8x8 grid, 800x800)
 Type 'help' for commands. Shortcuts: n s o r m t h q
=====================================================
"""

HELP_TEXT = """\
Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800).
                       Prompts for the coordinates if omitted.   (n)
  status               Funds, riders and their state/orders.     (s)
  orders               Details of all orders.                    (o)
  riders               Every recorded rider status change.       (r)
  map                  ASCII map with riders and active orders.  (m)
  tick [n]             Advance the simulation by n ticks (default 1). (t)
  history              Show command history.
  !!                   Repeat the previous command.
  help                 Show this help.                           (h)
  quit / exit          Save state and exit.                      (q/x)
"""


def _cmd_start(system: SystemManager, inputs: InputManager,
               display: DisplayManager, args: Sequence[str]) -> None:
    """Handle ``start``: create an order and show its route."""
    if args:
        values = inputs.parse_coordinates(args)
    else:
        print("Enter: restaurant_x restaurant_y customer_x customer_y (0-800)")
        values = inputs.parse_coordinates(
            inputs.read_line("start> ").split())
    result = system.submit_order(values[0:2], values[2:4])
    display.show_order_result(result, system.riders)


def _cmd_tick(system: SystemManager, inputs: InputManager,
              args: Sequence[str]) -> None:
    """Handle ``tick``: advance the simulation."""
    steps = inputs.parse_positive_int(args, 1, MAX_TICKS_PER_COMMAND)
    for _ in range(steps):
        system.tick()
    print(f"Advanced {steps} tick(s). Simulated time: "
          f"{system.simulated_time}. Funds: {system.funds}.")


def _cmd_history(inputs: InputManager) -> None:
    """Handle ``history``: list previous commands."""
    if not inputs.command_history:
        print("History is empty.")
        return
    for index, line in enumerate(inputs.command_history, start=1):
        print(f"{index:>4}  {line}")


def _dispatch(command: str, args: list[str], system: SystemManager,
              inputs: InputManager, display: DisplayManager) -> None:
    """Route a parsed command to its handler."""
    if command == "start":
        _cmd_start(system, inputs, display, args)
    elif command == "status":
        display.show_status(system)
    elif command == "orders":
        display.show_orders(system.order_manager.orders)
    elif command == "riders":
        display.show_rider_logs(system.riders)
    elif command == "map":
        print(display.render_map(system.riders,
                                 system.order_manager.active_orders()))
    elif command == "tick":
        _cmd_tick(system, inputs, args)
    elif command == "history":
        _cmd_history(inputs)
    elif command == "help":
        print(HELP_TEXT)
    elif command in ("quit", "exit"):
        system.shutdown()
    elif command == "":
        return


def _shutdown(system: SystemManager) -> None:
    """Persist the system state before exiting."""
    try:
        path = system.save_state(DEFAULT_STATE_PATH)
        print(f"State saved to {path}.")
    except OSError as exc:
        logger.error("Could not save state: %s", exc)
        print(f"Warning: could not save state ({exc}).")
    print("Goodbye.")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``). Pass
            ``--debug`` to enable debug logging.

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    level = logging.DEBUG if "--debug" in args else logging.WARNING
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    system = init_system()
    display = DisplayManager()
    inputs = InputManager()
    print(BANNER)

    while system.is_running:
        line = ""
        try:
            line = inputs.read_line("dispatch> ")
        except KeyboardInterrupt:
            print()
            line = "quit"
        try:
            line = inputs.expand(line)
            if not line.strip():
                continue
            inputs.record(line)
            command, cmd_args = inputs.parse_command(line)
            _dispatch(command, cmd_args, system, inputs, display)
        except InputError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:  # keep the simulator alive
            logger.exception("Unexpected failure while handling %r", line)
            print(f"Error: {exc}. The command was aborted and the system "
                  "state was checked.")
            system.check_consistency()

    _shutdown(system)
    return 0


if __name__ == "__main__":
    sys.exit(main())
