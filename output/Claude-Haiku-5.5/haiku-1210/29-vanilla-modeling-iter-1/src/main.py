"""Entry point for the food delivery dispatch simulator.

The interactive loop in InputManager drives simulated time: each ``tick``
command runs one or more iterations, where every iteration represents one
unit of time and every rider moves once.

Usage:
    python main.py [--config path/to/config.json] [--debug]
"""

import argparse
import copy
import logging
import sys

import config as config_module
import system as system_module
from display import DisplayManager
from input_manager import InputManager


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        argparse.Namespace: Parsed arguments.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true", help="enable debug logging")
    return parser.parse_args(argv)


def load_configuration(path):
    """Load the configuration file, falling back to defaults on error.

    Args:
        path: Optional configuration file path.

    Returns:
        dict: Effective configuration.
    """
    if not path:
        return copy.deepcopy(config_module.DEFAULT_CONFIG)
    try:
        return config_module.load_config(path)
    except (OSError, ValueError) as exc:
        print(f"Could not load configuration ({exc}); using defaults.", file=sys.stderr)
        return copy.deepcopy(config_module.DEFAULT_CONFIG)


def enable_history_keys():
    """Enable arrow-key line editing and history when readline is available."""
    try:
        import readline  # noqa: F401  (side effect: enables line editing)
    except ImportError:
        pass


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list.

    Returns:
        int: Process exit status.
    """
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    enable_history_keys()
    cfg = load_configuration(args.config)
    system = system_module.init_system(cfg)
    display = DisplayManager(system)
    manager = InputManager(system, display)
    try:
        manager.run()
    except Exception:  # last-resort guard so the program exits cleanly
        logging.getLogger("dispatch").exception("Unrecoverable error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
