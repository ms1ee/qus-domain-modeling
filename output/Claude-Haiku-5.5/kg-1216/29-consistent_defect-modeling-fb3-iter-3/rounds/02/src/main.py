"""Entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json] [--debug]

The main loop reads one command per iteration. Simulated time advances one
tick per ``tick`` command (or per iteration of the simulation loop when
``tick`` is issued). Unexpected exceptions are logged and the system state is
repaired so the session can continue.
"""

import logging
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import config  # noqa: E402
import system  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402

logger = logging.getLogger("dispatch")

BANNER = """==============================================
 Food Delivery Order Dispatch System (8x8 grid)
 Type 'help' for commands, 'quit' to exit.
=============================================="""


def main(argv=None):
    """Run the interactive dispatch simulator.

    Args:
        argv (list[str] or None): Command line arguments without the program
            name. Defaults to ``sys.argv[1:]``.

    Returns:
        int: Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    debug = "--debug" in argv
    argv = [arg for arg in argv if arg != "--debug"]
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config_path = argv[0] if argv else config.DEFAULT_CONFIG_PATH
    if config.load_settings(config_path):
        print("Loaded configuration from %s" % config_path)

    system_manager = system.init_system()
    display = DisplayManager(system_manager)
    commands = InputManager(system_manager, display)

    print(BANNER)
    while system_manager.running_state:
        try:
            line = input("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            output = commands.execute(line)
        except Exception:  # error recovery: keep the session alive
            logger.exception("Unexpected error while executing command")
            repaired = system_manager.check_consistency(repair=True)
            output = "Unexpected internal error; state checked and recovered."
            if repaired:
                logger.warning("Repaired issues: %s", repaired)
        if output:
            print(output)
    print("Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
