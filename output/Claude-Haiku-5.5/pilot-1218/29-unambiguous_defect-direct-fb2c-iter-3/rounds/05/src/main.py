"""Entry point for the Food Delivery Order Dispatch System simulator.

Usage:
    python src/main.py [--config FILE] [--log-file FILE] [--log-level LEVEL]
"""

import argparse
import logging
import sys

import config
import display_manager
import input_manager
import system


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        argparse.Namespace: Parsed options.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", dest="config_path", default=None,
                        help="JSON file overriding system parameters.")
    parser.add_argument("--log-file", dest="log_file", default=None,
                        help="Write debug/diagnostic logs to this file.")
    parser.add_argument("--log-level", dest="log_level", default=None,
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging level (default INFO with a log file, "
                             "otherwise WARNING).")
    return parser.parse_args(argv)


def setup_logging(log_file, log_level):
    """Configure the ``dispatch`` logger.

    Args:
        log_file: Optional path for a log file; if None logs go to stderr.
        log_level: Level name, or None for the default.
    """
    if log_level is None:
        level = logging.INFO if log_file else logging.WARNING
    else:
        level = getattr(logging, log_level)
    logging.basicConfig(
        level=level,
        filename=log_file,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Run the simulator.

    Args:
        argv: Optional argument list for testing purposes.

    Returns:
        int: Process exit status (0 on normal exit, 1 on configuration error).
    """
    args = parse_args(argv)
    setup_logging(args.log_file, args.log_level)

    if args.config_path:
        try:
            config.load_params(args.config_path)
        except (OSError, ValueError) as exc:
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 1

    sys_mgr = system.init_system()
    display = display_manager.DisplayManager()
    manager = input_manager.InputManager(sys_mgr, display)
    manager.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
