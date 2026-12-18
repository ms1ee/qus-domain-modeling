"""Entry point: command-line dispatch simulator for food delivery.

Run with ``python src/main.py``. Use ``--debug`` for verbose logging.
"""

import argparse
import logging
import math
import sys
from typing import List

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import assign_order, create_order
from order_model import STATUS_PENDING, STATUS_REJECTED
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

MAX_TICK_BATCH = 1000
MAX_RUN_TICKS = 10000


def cmd_start(args: List[str], inputs: InputManager) -> None:
    """Accept a new order, recruit if needed and assign it to a rider.

    Args:
        args: Optional four coordinate tokens.
        inputs: Input manager used for interactive prompts.
    """
    if args:
        coords = InputManager.parse_coordinates(args)
    else:
        coords = inputs.prompt_coordinates()
        if coords is None:
            print("Order entry cancelled.")
            return

    order = create_order(coords)
    pending = sum(1 for o in SystemManager.orders() if o.status == STATUS_PENDING)
    recruited = SystemManager.maybe_recruit(pending)

    if not SystemManager.riders():
        order.status = STATUS_REJECTED
        print("Order rejected: no rider available and funds are insufficient to recruit one "
              f"(need >= 300, have {SystemManager.funds()}).")
        return

    rider = assign_order(order)
    points = PathPlanner.plan_route((rider.x, rider.y), [order.res_pos, order.cus_pos])
    ticks = PathPlanner.estimate_ticks(points, rider.speed)
    print(DisplayManager.format_order_result(order, rider, recruited is not None,
                                             points, ticks))
    print(DisplayManager.render_map(route=points))


def cmd_status(args: List[str], inputs: InputManager) -> None:
    """Print the system status snapshot."""
    print(DisplayManager.format_status(SystemManager.funds(), SystemManager.riders(),
                                       SystemManager.tick()))


def cmd_orders(args: List[str], inputs: InputManager) -> None:
    """Print every order's details."""
    print(DisplayManager.format_orders(SystemManager.orders()))


def cmd_riders(args: List[str], inputs: InputManager) -> None:
    """Print each rider's status-change log."""
    print(DisplayManager.format_rider_logs(SystemManager.riders()))


def cmd_map(args: List[str], inputs: InputManager) -> None:
    """Print the ASCII map with riders and active orders."""
    print(DisplayManager.render_map())


def _parse_count(args: List[str], default: int, maximum: int) -> int:
    """Parse an optional positive integer argument.

    Raises:
        ValueError: If the argument is not a positive integer within bounds.
    """
    if not args:
        return default
    try:
        count = int(args[0])
    except ValueError:
        raise ValueError(f"'{args[0]}' is not an integer") from None
    if not 1 <= count <= maximum:
        raise ValueError(f"tick count must be between 1 and {maximum}")
    return count


def cmd_tick(args: List[str], inputs: InputManager) -> None:
    """Advance the simulation by one or more ticks."""
    steps = _parse_count(args, 1, MAX_TICK_BATCH)
    completed = SystemManager.advance_tick(steps)
    print(f"Advanced {steps} tick(s); now at tick {SystemManager.tick()}.")
    if completed:
        print("Completed orders: " + ", ".join(str(c) for c in completed))


def cmd_run(args: List[str], inputs: InputManager) -> None:
    """Advance the simulation until no active orders remain."""
    completed: List[int] = []
    steps = 0
    while steps < MAX_RUN_TICKS:
        if not any(r.active_orders() for r in SystemManager.riders()):
            break
        completed.extend(SystemManager.advance_tick(1))
        steps += 1
    print(f"Ran {steps} tick(s); now at tick {SystemManager.tick()}.")
    if completed:
        print("Completed orders: " + ", ".join(str(c) for c in completed))
    if steps >= MAX_RUN_TICKS:
        print("Stopped: tick limit reached while orders remained active.")


def cmd_save(args: List[str], inputs: InputManager) -> None:
    """Save the simulation state to a JSON file."""
    path = SystemManager.save_state(args[0]) if args else SystemManager.save_state()
    print(f"State saved to {path}.")


def cmd_history(args: List[str], inputs: InputManager) -> None:
    """Print the command history."""
    if not inputs.history:
        print("No commands yet.")
        return
    for index, text in enumerate(inputs.history, start=1):
        print(f"  {index:>3}  {text}")


def cmd_help(args: List[str], inputs: InputManager) -> None:
    """Print the help text."""
    print(DisplayManager.HELP_TEXT if hasattr(DisplayManager, "HELP_TEXT")
          else _help_text())


def _help_text() -> str:
    """Return the help text from the display module."""
    from display import HELP_TEXT
    return HELP_TEXT


def cmd_quit(args: List[str], inputs: InputManager) -> None:
    """Stop the main loop."""
    SystemManager.stop()
    print("Goodbye.")


HANDLERS = {
    "start": cmd_start,
    "status": cmd_status,
    "orders": cmd_orders,
    "riders": cmd_riders,
    "map": cmd_map,
    "tick": cmd_tick,
    "run": cmd_run,
    "save": cmd_save,
    "history": cmd_history,
    "help": cmd_help,
    "quit": cmd_quit,
    "exit": cmd_quit,
}


def dispatch(inputs: InputManager, line: str) -> None:
    """Resolve a raw line and execute the matching command handler.

    Args:
        inputs: Input manager holding history.
        line: Raw user input.
    """
    command, args = inputs.resolve(line)
    HANDLERS[command](args, inputs)


def main(argv=None) -> int:
    """Run the interactive command loop.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    options = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if options.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    init_system()
    inputs = InputManager()
    print(DisplayManager.banner())

    while SystemManager.is_running():
        try:
            line = inputs.read_line()
        except (EOFError, KeyboardInterrupt):
            print()
            SystemManager.stop()
            break
        if not line:
            continue
        try:
            dispatch(inputs, line)
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:  # noqa: BLE001 - keep the simulator alive
            logger.exception("Unexpected failure while handling '%s'", line)
            print(f"Unexpected error: {exc}. The system state has been preserved.")

        for issue in SystemManager.check_consistency():
            print(f"Consistency warning: {issue}")

    _ = globalvar  # state store remains valid until process exit
    _ = math
    return 0


if __name__ == "__main__":
    sys.exit(main())
