"""Entry point of the Beijing Subway fare calculation CLI.

Usage (from the project root):

    python -m src.main
    python -m src.main --format json --mode least_transfer --output_file out/result.json
    python -m src.main --check_data
"""

import sys
from typing import List, Optional

try:
    from .cli import build_arg_parser, run_session
    from .data_loader import DataLoadError, build_network, load_subway_data
    from .data_manager import check_data_integrity
    from .route_service import RouteService
except ImportError:
    from cli import build_arg_parser, run_session
    from data_loader import DataLoadError, build_network, load_subway_data
    from data_manager import check_data_integrity
    from route_service import RouteService


def validate_arguments(args, network) -> Optional[str]:
    """Return an error message for invalid command-line arguments, or None."""
    if args.max_transfers is not None and args.max_transfers < 0:
        return "--max_transfers must be a non-negative integer"
    if args.line_preference and args.line_preference not in network.line_names():
        available = ", ".join(network.line_names())
        return f"Unknown line preference '{args.line_preference}'. Available lines: {available}"
    return None


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        data = load_subway_data()
        network = build_network(data)
    except DataLoadError as exc:
        print(f"Error: failed to load subway data: {exc}", file=sys.stderr)
        return 1

    if args.check_data:
        issues = check_data_integrity(data)
        if not issues:
            print("Data integrity check passed.")
            return 0
        print("Data integrity check found the following issues:")
        for issue in issues:
            print(f"  - {issue}")
        return 1

    error = validate_arguments(args, network)
    if error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    return run_session(args, network, RouteService(network))


if __name__ == "__main__":
    sys.exit(main())
