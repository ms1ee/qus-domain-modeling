"""Route query service: input parsing, validation and path/fare computation."""

from fare_calculator import Sum_money  # noqa: F401  (fare is computed in report.build_summary)
from pathfinding import PathfindingConfig, ShortestPath
from report import build_summary


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """Raised when the input does not follow 'Starting Station; Ending Station'."""


class StationNotFoundError(QueryError):
    """Raised when a station name does not exist in the network."""


class PathNotFoundError(QueryError):
    """Raised when no path satisfies the query constraints."""


def parse_query_input(text):
    """Parse 'Starting Station; Ending Station' (ASCII or full-width semicolon).

    Returns:
        (start_name, end_name) with surrounding whitespace removed.

    Raises:
        InputFormatError: If the format is wrong.
    """
    if not isinstance(text, str) or not text.strip():
        raise InputFormatError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    parts = text.replace("；", ";").split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError("Input format incorrect, please use 'Starting Station; Ending Station' format")
    return parts[0].strip(), parts[1].strip()


def parse_line_preference(text):
    """Parse a comma-separated line preference string into a list of line names."""
    if not text:
        return []
    return [item.strip() for item in text.split(",") if item.strip()]


class RouteQueryService:
    """Executes route queries against a SubwayNetwork."""

    def __init__(self, network):
        self._network = network

    def _resolve(self, raw, label):
        std = self._network.standardize_name(raw)
        if std is None:
            raise StationNotFoundError(f"{label} station '{raw}' does not exist, please check the station name")
        return std

    def query(self, start_raw, end_raw, config=None) -> dict:
        """Compute the route between two stations and return a result dict.

        Raises:
            QueryError (or a subclass) on any user-facing failure.
        """
        config = config if config is not None else PathfindingConfig()
        network = self._network

        start = self._resolve(start_raw, "Starting")
        end = self._resolve(end_raw, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        known_lines = set(network.line_names())
        for line in config.preferred_lines:
            if line not in known_lines:
                raise QueryError(f"unknown line preference '{line}'")

        src = network.station_to_number[start]
        dst = network.station_to_number[end]
        try:
            search = ShortestPath(network.graph, src, config)
        except (ValueError, KeyError) as exc:
            raise QueryError(f"path calculation failed: {exc}") from exc

        if not search.has_path(dst):
            raise PathNotFoundError(
                f"no path from '{start}' to '{end}' satisfying the given constraints")

        numbers, edges = search.path_with_edges(dst)
        names = [network.number_to_name[n] for n in numbers]

        try:
            summary = build_summary(names, edges, network.station_lines())
        except (ValueError, TypeError) as exc:
            raise QueryError(f"fare calculation failed: {exc}") from exc

        result = {
            "query": {
                "start": start,
                "end": end,
                "mode": config.mode,
                "max_transfers": config.max_transfers,
                "line_preference": list(config.preferred_lines),
            },
        }
        result.update(summary)
        result["transfer_count"] = search.get_transfer_count(dst)
        return result
