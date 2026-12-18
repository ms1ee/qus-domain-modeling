"""Query service: validates user input and produces path summaries."""

from path_report import build_path_summary
from pathfinding import VALID_MODES, MODE_SHORTEST_DISTANCE, PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Raised for user-facing query failures (bad input, no route, etc.)."""


def parse_line_preference(network, text):
    """Resolve a comma-separated line preference string to official line names."""
    if text is None:
        return []
    resolved = []
    for raw in str(text).split(","):
        raw = raw.strip()
        if not raw:
            continue
        line = network.standardize_line(raw)
        if line is None:
            raise QueryError(f"Line '{raw}' does not exist, please check the line name")
        if line not in resolved:
            resolved.append(line)
    return resolved


class QueryService:
    """Runs validated route queries against a SubwayNetwork."""

    def __init__(self, network):
        self._network = network

    def query(
        self,
        start_name,
        end_name,
        mode=MODE_SHORTEST_DISTANCE,
        max_transfers=None,
        line_preference=None,
    ):
        """Compute the route between two stations and return its summary dict."""
        network = self._network

        start = network.standardize_station_name(str(start_name))
        if start is None:
            raise QueryError(
                f"Starting station '{str(start_name).strip()}' does not exist, "
                "please check the station name"
            )
        end = network.standardize_station_name(str(end_name))
        if end is None:
            raise QueryError(
                f"Ending station '{str(end_name).strip()}' does not exist, "
                "please check the station name"
            )
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        if mode not in VALID_MODES:
            raise QueryError(f"Unsupported query mode '{mode}'")
        if max_transfers is not None and (not isinstance(max_transfers, int) or max_transfers < 0):
            raise QueryError("Maximum transfers must be a non-negative integer")

        preferred = parse_line_preference(network, line_preference)

        config = PathfindingConfig()
        config.mode = mode
        config.max_transfers = max_transfers
        config.preferred_lines = preferred

        source_number = network.station_number(start)
        target_number = network.station_number(end)
        try:
            shortest = ShortestPath(network.graph, source_number, config)
        except ValueError as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        if not shortest.has_path_to(target_number):
            if max_transfers is not None:
                raise QueryError(
                    f"No route from '{start}' to '{end}' within {max_transfers} transfer(s)"
                )
            raise QueryError(f"No route found from '{start}' to '{end}'")

        query_info = {
            "start": start,
            "end": end,
            "mode": mode,
            "max_transfers": max_transfers,
            "line_preference": preferred,
        }
        try:
            return build_path_summary(network, shortest, target_number, query_info)
        except (ValueError, TypeError, KeyError) as exc:
            raise QueryError(f"Fare or path calculation failed: {exc}") from exc
