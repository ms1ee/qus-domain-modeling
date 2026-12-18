"""Command-line entry point for the food delivery dispatch simulator.

Each pass through the main loop is one simulated tick: the user enters a
command (or a blank line), the command runs, and then every rider advances.
"""

import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config  # noqa: E402
from order_model import validate_coordinates  # noqa: E402,F401
from system import init_system  # noqa: E402

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800)
  status  (st)         Show funds and rider status
  orders  (o)          Show all orders and their details
  riders  (r)          Show every rider's status-change log
  map     (m)          Show the ASCII map with riders and orders
  history (hist)       Show command history
  save [path]          Save system state to a JSON file
  help    (h, ?)       Show this help
  quit    (q), exit    Exit the simulator
  !!                   Repeat the last command
  !n                   Repeat history entry n
Each command advances the simulation by one tick."""


def _cmd_start(system, cmd):
    """Handle the ``start`` command.

    Args:
        system: The SystemManager.
        cmd: Parsed Command.
    """
    if cmd.arguments:
        coords = system.input_manager.parse_coordinates(cmd.arguments)
    else:
        coords = system.input_manager.prompt_coordinates()
    result = system.dispatch_order(coords)
    print(system.display.format_dispatch(result))


def _cmd_status(system, cmd):
    """Handle the ``status`` command."""
    print(system.display.format_status())


def _cmd_orders(system, cmd):
    """Handle the ``orders`` command."""
    print(system.display.format_orders())


def _cmd_riders(system, cmd):
    """Handle the ``riders`` command."""
    print(system.display.format_riders())


def _cmd_map(system, cmd):
    """Handle the ``map`` command."""
    print(system.display.render_map())


def _cmd_history(system, cmd):
    """Handle the ``history`` command."""
    if not system.input_manager.commandHistory:
        print("No commands in history.")
        return
    for index, text in enumerate(system.input_manager.commandHistory, 1):
        print(f"  {index:>3}  {text}")


def _cmd_help(system, cmd):
    """Handle the ``help`` command."""
    print(HELP_TEXT)


def _cmd_save(system, cmd):
    """Handle the ``save`` command.

    Args:
        system: The SystemManager.
        cmd: Parsed Command; an optional first argument gives the path.
    """
    path = cmd.arguments[0] if cmd.arguments else None
    if system.save_state(path):
        print(f"State saved to {path or system.settings['state_file']}")
    else:
        print("Error: could not save state (see log for details).")


def _cmd_quit(system, cmd):
    """Handle the ``quit`` and ``exit`` commands."""
    system.shutdown()
    print("Goodbye.")


COMMAND_HANDLERS = {
    "start": _cmd_start,
    "status": _cmd_status,
    "orders": _cmd_orders,
    "riders": _cmd_riders,
    "map": _cmd_map,
    "history": _cmd_history,
    "help": _cmd_help,
    "save": _cmd_save,
    "quit": _cmd_quit,
    "exit": _cmd_quit,
}


def execute(system, cmd):
    """Run the handler for a parsed command.

    Args:
        system: The SystemManager.
        cmd: Parsed Command.
    """
    handler = COMMAND_HANDLERS[cmd.name]
    handler(system, cmd)


def run(system):
    """Run the interactive simulation loop until the user quits.

    Each iteration reads one command, executes it, advances the simulation
    by one tick, and reports events and consistency problems.

    Args:
        system: An initialised SystemManager.
    """
    print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
    while system.is_running:
        prompt = f"dispatch[t={system.current_tick}]> "
        try:
            line = system.input_manager.read_line(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            break

        try:
            cmd = system.input_manager.parse(line)
            if cmd is not None:
                system.input_manager.remember(cmd.raw)
                execute(system, cmd)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (ValueError, RuntimeError) as exc:
            print(f"Error: {exc}")
        except Exception as exc:  # Keep the simulator alive on bugs.
            logger.exception("Unexpected error: %s", exc)
            print("Internal error occurred; state has been checked and "
                  "the simulator continues.")

        if not system.is_running:
            break

        events = system.tick()
        text = system.display.format_tick_events(events)
        if text:
            print(text)

        issues = system.check_consistency()
        if issues:
            for issue in issues:
                logger.warning("Consistency issue: %s", issue)
            for fix in system.recover_state():
                print(f"Recovered: {fix}")

    print("Simulation ended.")


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list; defaults to ``sys.argv[1:]``.

    Returns:
        Parsed argparse Namespace.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", dest="config_path", default=None,
                        help="path to a JSON configuration file")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="path of the log file (default: dispatch.log)")
    parser.add_argument("--debug", action="store_true",
                        help="enable verbose debug logging")
    return parser.parse_args(argv)


def setup_logging(log_file, debug=False):
    """Configure logging to a file, plus stderr in debug mode.

    Args:
        log_file: Path of the log file.
        debug: When True, log DEBUG messages to stderr as well.
    """
    level = logging.DEBUG if debug else logging.INFO
    handlers = [logging.FileHandler(log_file, encoding="utf-8")]
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit status.
    """
    args = parse_args(argv)
    setup_logging(args.log_file, args.debug)
    try:
        system = init_system(args.config_path)
    except Exception as exc:  # Fall back to defaults if setup fails.
        logger.exception("Initialisation failed: %s", exc)
        system = init_system(None)
    run(system)
    return 0


if __name__ == "__main__":
    sys.exit(main())
