"""Route query service: resolves stations, computes paths, fares and summaries.

This module is the bridge between the repository, the path algorithms, and the
fare calculator. It produces a ``RouteResult`` for the reporting layer.
"""

from typing import List, Optional, Tuple

from fare_calculator import Sum_money, calculate_estimated_time
from models import RouteResult, RouteSegment, Transfer
from pathfinding import (
    DEFAULT_MAX_TRANSFERS,
    DEFAULT_MODE,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)
from repository import DataRepository

TRANSFER_TIME_MINUTES = 5.0


class QueryError(Exception):
    """Raised for any query that cannot be answered."""


class StationNotFoundError(QueryError):
    """Raised when a station name cannot be matched to any station."""


class RouteService:
    """Answers route and fare queries against a ``DataRepository``."""

    def __init__(self, repository: DataRepository) -> None:
        self.repository = repository

    def resolve_station(self, text: str, role: str) -> Tuple[str, bool]:
        """Resolve user text to a canonical station name.

        Args:
            text: User-entered station name.
            role: "Starting" or "Ending", used in error messages.

        Returns:
            ``(canonical_name, fuzzy)``.

        Raises:
            StationNotFoundError: If no station matches.
        """
        name, fuzzy = self.repository.resolve_station(text)
        if name is None:
            raise StationNotFoundError(
                f"{role} station '{text}' does not exist, please check the station name"
            )
        return name, fuzzy

    def query(
        self,
        start_text: str,
        end_text: str,
        mode: str = DEFAULT_MODE,
        max_transfers: Optional[int] = DEFAULT_MAX_TRANSFERS,
        preferred_lines: Optional[List[str]] = None,
    ) -> RouteResult:
        """Compute the route, fare and summary between two stations.

        Raises:
            StationNotFoundError: If a station name cannot be resolved.
            QueryError: For logical errors, missing paths, or calculation failures.
        """
        notes: List[str] = []
        start, start_fuzzy = self.resolve_station(start_text, "Starting")
        end, end_fuzzy = self.resolve_station(end_text, "Ending")
        if start_fuzzy:
            notes.append(f"'{start_text.strip()}' was matched to the nearest station '{start}'")
        if end_fuzzy:
            notes.append(f"'{end_text.strip()}' was matched to the nearest station '{end}'")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        try:
            config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred_lines)
        except ValueError as exc:
            raise QueryError(str(exc)) from exc

        try:
            source_number = self.repository.number_of(start)
            target_number = self.repository.number_of(end)
            finder = ShortestPath(self.repository.graph, source_number, config)
            if not finder.has_path_to(target_number):
                raise QueryError(f"No route found from '{start}' to '{end}' within the transfer limit")
            stations, edges = finder.path_with_edges(target_number)
        except QueryError:
            raise
        except PathNotFoundError as exc:
            raise QueryError(f"No route found from '{start}' to '{end}'") from exc
        except Exception as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        # stations/edges are in source-to-target (travel) order.
        travel_names = [self.repository.name_of(number) for number in stations]
        station_sequence = list(reversed(travel_names))
        segments = self._build_segments(travel_names, edges)
        transfers = self._build_transfers(segments)
        lines: List[str] = []
        for segment in segments:
            if segment.line not in lines:
                lines.append(segment.line)

        try:
            total_distance = sum(edge.distance for edge in edges)
            fare = Sum_money(total_distance)
            minutes = calculate_estimated_time(total_distance, len(transfers))
        except Exception as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        return RouteResult(
            start_station=start,
            end_station=end,
            mode=mode,
            max_transfers=max_transfers,
            preferred_lines=list(preferred_lines) if preferred_lines else [],
            station_sequence=station_sequence,
            segments=segments,
            transfers=transfers,
            lines=lines,
            total_distance_m=float(total_distance),
            transfer_count=len(transfers),
            fare_yuan=fare,
            estimated_time_minutes=minutes,
            notes=notes,
        )

    @staticmethod
    def _build_segments(travel_names: List[str], travel_edges: list) -> List[RouteSegment]:
        """Group consecutive edges on the same line into route segments.

        Args:
            travel_names: Station names in travel order (start to end).
            travel_edges: Edges in travel order; ``travel_edges[i]`` joins
                ``travel_names[i]`` and ``travel_names[i + 1]``.
        """
        segments: List[RouteSegment] = []
        if not travel_edges:
            return segments

        def make_segment(first: int, end: int, line: str) -> RouteSegment:
            distance = sum(edge.distance for edge in travel_edges[first:end])
            return RouteSegment(
                line=line,
                from_station=travel_names[first],
                to_station=travel_names[end],
                distance_m=float(distance),
                station_names=travel_names[first:end + 1],
            )

        current_line = travel_edges[0].line
        seg_start = 0
        for index, edge in enumerate(travel_edges):
            if edge.line != current_line:
                segments.append(make_segment(seg_start, index, current_line))
                current_line = edge.line
                seg_start = index
        segments.append(make_segment(seg_start, len(travel_edges), current_line))
        return segments

    @staticmethod
    def _build_transfers(segments: List[RouteSegment]) -> List[Transfer]:
        """Derive transfers from the boundaries between consecutive segments."""
        transfers: List[Transfer] = []
        for previous, following in zip(segments, segments[1:]):
            transfers.append(
                Transfer(
                    station_name=previous.to_station,
                    from_line=previous.line,
                    to_line=following.line,
                    transfer_time_minutes=TRANSFER_TIME_MINUTES,
                )
            )
        return transfers
