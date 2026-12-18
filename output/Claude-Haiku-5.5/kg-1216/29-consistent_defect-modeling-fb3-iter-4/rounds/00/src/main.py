"""Command-line entry point for the Food Delivery Dispatch Simulator.

Usage:
    python src/main.py [--config CONFIG.json] [--log-level LEVEL] [--log-file FILE]
"""

import argparse
import logging
import sys
from typing import Optional, Sequence

from system import init_system


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse arguments, configure logging and run the simulator.

    Args:
        argv: Optional argument list (defaults to sys.argv).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="logging verbosity")
    parser.add_argument("--log-file", default=None,
                        help="write logs to this file instead of stderr")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )

    system = init_system(args.config)
    system.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
