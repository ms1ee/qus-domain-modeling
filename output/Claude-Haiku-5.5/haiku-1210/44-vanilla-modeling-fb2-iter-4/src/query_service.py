"""Query orchestration: validation, path search, transfers, fare and summary."""

import datetime
from dataclasses import dataclass

from errors import (
    CalculationError,
    InputFormatError,
    InvalidQueryError,
    NoPathError,
    StationNotFoundError,
    SubwayError,
)
from fare_calculator import Sum_money, calculate_estimated_time
from models import PathSummary, Route, Transfer
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class QueryResult:
    """Complete result of one fare query."""

    start_station: str
    end_station: str
    mode: str
    route: Route
    fare_yuan: int
    summary: PathSummary
    timestamp: datetime.datetime


def parse_query_text(text):
    """Split 'Starting Station; Ending Station' into two raw station names.

    Raises:
        InputFormatError: If the text does not contain exactly one separator
            with non-empty names on both sides.
    """
    if not isinstance(text, str):
        raise InputFormatError()
    normalized = text.strip().replace("\uff1b", ";")
    parts = normalized.split(";")
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        raise InputFormatError()
    return parts[0].strip(), parts[1].strip()


def _unique(items):
    """Return items without duplicates, preserving first-seen order."""
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


class QueryService:
    """Runs fare queries against a SubwayNetwork."""

    def __init__(self, network):
        self.network = network

    def resolve_station(self, raw_name, role):
        """Return the official station name for ``raw_name`` or raise."""
        canonical = self.network.standardize_station_name(raw_name)
        if canonical is None:
            raise StationNotFoundError(str(raw_name).strip(), role)
        return canonical

    def query(self, start_raw, end_raw, config=None):
        """Compute the route, fare and summary between two stations.

        Raises:
            SubwayError subclasses for invalid input, unknown stations,
            unreachable destinations, or calculation failures.
        """
        config = config or PathfindingConfig()
        start = self.resolve_station(start_raw, "Starting")
        end = self.resolve_station(end_raw, "Ending")
        if start == end:
            raise InvalidQueryError("Starting station cannot be the same as the ending station")

        try:
            source = self.network.get_station_number(start)
            target = self.network.get_station_number(end)
            searcher = ShortestPath(self.network.graph, source, config)
            numbers, edges = searcher.path_with_edges(target)
        except NoPathError as exc:
            hint = ""
            if config.max_transfers is not None:
                hint = " (try a larger --max_transfers value)"
            raise NoPathError(
                f"No route found from '{start}' to '{end}' under the current settings{hint}"
            ) from exc
        except SubwayError:
            raise
        except Exception as exc:
            raise CalculationError(f"Path calculation failed: {exc}") from exc

        try:
            names = [self.network.number_to_station[n] for n in numbers]
            edge_lines = [edge.line for edge in edges]
            transfers = self._extract_transfers(names, edges)
            involved = _unique(edge_lines)
            distance = float(sum(edge.distance for edge in edges))
            transfer_count = len(transfers)
            fare = Sum_money(distance)
            estimated = calculate_estimated_time(distance, transfer_count)
        except Exception as exc:
            raise CalculationError(f"Fare calculation failed: {exc}") from exc

        route = Route(
            station_sequence=names,
            total_distance_meters=distance,
            transfer_count=transfer_count,
            involved_lines=involved,
            transfers=transfers,
            edge_lines=edge_lines,
        )
        summary = PathSummary(
            total_distance_km=distance / 1000.0,
            total_fare_yuan=fare,
            transfer_count=transfer_count,
            estimated_time_minutes=estimated,
        )
        return QueryResult(
            start_station=start,
            end_station=end,
            mode=config.mode,
            route=route,
            fare_yuan=fare,
            summary=summary,
            timestamp=datetime.datetime.now(),
        )

    @staticmethod
    def _extract_transfers(names, edges):
        """Identify transfer stations where consecutive edges change line."""
        transfers = []
        for idx in range(len(edges) - 1):
            if edges[idx].line != edges[idx + 1].line:
                transfers.append(
                    Transfer(
                        station_name=names[idx + 1],
                        from_line=edges[idx].line,
                        to_line=edges[idx + 1].line,
                    )
                )
        return transfers
