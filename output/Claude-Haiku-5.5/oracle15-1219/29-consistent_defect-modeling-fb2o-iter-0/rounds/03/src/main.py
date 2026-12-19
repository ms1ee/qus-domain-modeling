"""Entry point for the food delivery dispatch command-line simulator.

Usage:
    python src/main.py [config.json]

Each iteration of the main loop reads one command and then advances the
simulation by one tick.
"""

from __future__ import annotations

import logging
import sys
from typing import List, Optional

from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from system import init_system

LOG_FILE = "dispatch.log"


def configure_logging() -> None:
    """Send diagnostic logs to a file so the console stays clean."""
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Run the interactive simulation loop.

    Args:
        argv: Command-line arguments. argv[1], if given, is the JSON
            configuration file path.

    Returns:
        Process exit code.
    """
    args = list(sys.argv if argv is None else argv)
    config_path = args[1] if len(args) > 1 else "config.json"
    configure_logging()

    system = init_system(config_path)
    order_manager = OrderManager(system)
    display = DisplayManager()
    inp = InputManager(system, order_manager, display)

    print("Food Delivery Dispatch Simulator")
    print("Type 'help' for a list of commands.")

    while system.running_state:
        try:
            line = input(f"[t={system.current_tick}] dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            system.stop()
            break
        inp.handle(line)
        if system.running_state:
            try:
                inp.advance(1)
            except Exception as exc:  # recover from unexpected failures
                logging.getLogger(__name__).exception("tick failed")
                print(f"Simulation error (state recovered): {exc}")
                system.check_consistency()

    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
