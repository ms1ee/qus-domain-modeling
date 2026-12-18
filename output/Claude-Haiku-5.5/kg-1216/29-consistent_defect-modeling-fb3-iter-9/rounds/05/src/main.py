"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [--config FILE] [--state FILE] [--log-level LEVEL]
                       [--log-file FILE]

The main loop reads one command per iteration; each ``tick`` advances the
simulated clock by one unit of time.
"""
from __future__ import annotations

import argparse
import logging
import sys
from typing import Optional

try:  # Optional line editing and history on platforms that support it.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover - platform dependent
    readline = None  # type: ignore[assignment]

from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from system import init_system

logger = logging.getLogger("dispatch")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser.

    Returns:
        A configured ArgumentParser.
    """
    parser = argparse.ArgumentParser(description="Food delivery order dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--state", help="JSON file to save the system state to on exit")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity (default: WARNING)")
    parser.add_argument("--log-file", help="optional file receiving log output")
    return parser


def configure_logging(level: str, log_file: Optional[str]) -> None:
    """Configure the root logger for console or file output.

    Args:
        level: Logging level name.
        log_file: Optional path of a log file; console logging is used when
            not provided.
    """
    handler: logging.Handler
    if log_file:
        handler = logging.FileHandler(log_file, encoding="utf-8")
    else:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level))


def run(argv: Optional[list[str]] = None) -> int:
    """Run the interactive simulator loop.

    Args:
        argv: Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code (0 on normal exit).
    """
    args = build_parser().parse_args(argv)
    configure_logging(args.log_level, args.log_file)

    try:
        system = init_system(args.config)
    except Exception:  # pragma: no cover - defensive start-up guard
        logger.exception("Failed to initialise the system")
        return 1

    display = DisplayManager(system)
    input_manager = InputManager(system, display)

    print("Food Delivery Order Dispatch System")
    print("Type 'help' for commands. Map is 800x800 units (8x8 cells).")

    while system.is_running:
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            output = input_manager.execute(line)
        except Exception as exc:  # Error recovery: keep the loop alive.
            logger.exception("Unexpected error while executing '%s'", line)
            fixes = system.check_consistency()
            output = f"Unexpected error: {exc}. The system state was checked"
            output += f" ({len(fixes)} repair(s))." if fixes else " (no repairs needed)."
        if output:
            print(output)

    if args.state:
        try:
            system.save_state(args.state)
            print(f"System state saved to {args.state}.")
        except OSError as exc:
            logger.error("Could not save state: %s", exc)
            print(f"Warning: could not save state: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(run())
