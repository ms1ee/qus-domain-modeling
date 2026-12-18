"""Query service: resolves station names, computes routes and fares.

``SubwayQueryService.run`` produces a ``QueryResult`` that contains the full
route description (stations, line segments, transfers), distance, fare,
estimated time and a ``PathSummary``. Presentation is handled by ``reporting``.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from errors import (FareCalculationError, NoRouteError, SameStationError,
                    StationNotFoundError)
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class PathSummary:
    """Key figures extracted from a route."""

    total_distance_km: float
    total_fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float


@dataclass
class QueryResult:
    """Complete result of a single route query."""

    start_station: str
    end_station: str
    mode: str
    max_transfers: Optional[int]
    line_preference: Optional[str]
    timestamp: str
    stations: list
    segments: list
    transfers: list
    lines: list
    distance_m: float
    fare_yuan: int
    transfer_count: int
    estimated_time_minutes: float
    summary: PathSummary


class SubwayQueryService:
    """Computes routes and fares for station pairs on a ``SubwayNetwork``."""

    def __init__(self, network):
        self._network = network

    def run(self, start_name, end_name, config=None) -> QueryResult:
        """Answer a query from ``start_name`` to ``end_name``.

        Raises:
            StationNotFoundError: If a station name is unknown.
            SameStationError: If both stations are the same.
            NoRouteError: If no path satisfies the constraints.
            FareCalculationError: If fare/time calculation fails.
        """
        config = config if config is not None else PathfindingConfig()

        start = self._network.find_station(start_name)
        if start is None:
            raise StationNotFoundError(start_name, "Starting")
        end = self._network.find_station(end_name)
        if end is None:
            raise StationNotFoundError(end_name, "Ending")
        if start == end:
            raise SameStationError()

        try:
            sp = self._network.shortest_path(start, end, config)
        except (ValueError, KeyError) as exc:
            raise NoRouteError(f"path calculation failed: {exc}") from exc

        end_number = self._network.number_of(end)
        if not sp.has_path_to(end_number):
            if config.max_transfers is not None:
                raise NoRouteError(
                    f"no route from '{start}' to '{end}' within "
                    f"{config.max_transfers} transfer(s)")
            raise NoRouteError(f"no route from '{start}' to '{end}'")

        numbers, edges = sp.path_with_edges(end_number)
        stations = [self._network.name_of(n) for n in numbers]
        distance = float(sum(edge.weight for edge in edges))
        segments, transfers, lines = self._build_segments(stations, edges)
        transfer_count = len(transfers)

        try:
            fare = Sum_money(distance)
            minutes = calculate_estimated_time(distance, transfer_count)
        except FareCalculationError:
            raise
        except (ValueError, TypeError) as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        summary = PathSummary(
            total_distance_km=distance / 1000.0,
            total_fare_yuan=fare,
            transfer_count=transfer_count,
            estimated_time_minutes=minutes,
        )
        return QueryResult(
            start_station=start,
            end_station=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=", ".join(config.preferred_lines) if config.preferred_lines else None,
            timestamp=datetime.now().isoformat(timespec="seconds"),
            stations=stations,
            segments=segments,
            transfers=transfers,
            lines=lines,
            distance_m=distance,
            fare_yuan=fare,
            transfer_count=transfer_count,
            estimated_time_minutes=minutes,
            summary=summary,
        )

    @staticmethod
    def _build_segments(stations, edges):
        """Group the path into per-line segments and list transfers.

        Returns:
            ``(segments, transfers, lines)`` where ``segments`` is a list of
            ``{"line": str, "stations": [str]}``, ``transfers`` a list of
            ``{"station": str, "from_line": str, "to_line": str}`` and ``lines``
            the unique line names in travel order.
        """
        segments = []
        for i, edge in enumerate(edges):
            a, b = stations[i], stations[i + 1]
            if segments and segments[-1]["line"] == edge.line:
                segments[-1]["stations"].append(b)
            else:
                segments.append({"line": edge.line, "stations": [a, b]})

        transfers = []
        for k in range(1, len(segments)):
            transfers.append({
                "station": segments[k]["stations"][0],
                "from_line": segments[k - 1]["line"],
                "to_line": segments[k]["line"],
            })

        lines = []
        for seg in segments:
            if seg["line"] not in lines:
                lines.append(seg["line"])
        return segments, transfers, lines
