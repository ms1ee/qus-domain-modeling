"""Command-line entry point for the Food Delivery Order Dispatch Simulator.

Usage:
    python src/main.py [--config FILE] [--log-file FILE] [--debug]
"""

import argparse
import logging
import sys

import config
from display import DisplayManager
from input_manager import InputManager
from system import init_system

try:  # Enables arrow-key history on platforms that provide readline.
    import readline  # noqa: F401
except ImportError:
    pass


def _setup_logging(log_file, debug):
    """Configure file-based logging so that stdout stays clean for the user."""
    logging.basicConfig(
        filename=log_file,
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def parse_args(argv=None):
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=config.DEFAULT_CONFIG_FILE,
                        help="JSON configuration file for system parameters")
    parser.add_argument("--log-file", default="dispatch.log",
                        help="Log file path")
    parser.add_argument("--debug", action="store_true",
                        help="Enable debug-level logging")
    return parser.parse_args(argv)


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    _setup_logging(args.log_file, args.debug)
    loaded = config.load_config(args.config)
    if loaded:
        print(f"Loaded configuration from {args.config}.")
    system = init_system()
    display = DisplayManager(system)
    InputManager(system, display).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
