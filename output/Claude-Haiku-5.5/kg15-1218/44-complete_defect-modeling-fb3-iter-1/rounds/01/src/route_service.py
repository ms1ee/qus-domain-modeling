"""Route planning service combining path search, segments, transfers and fare."""

from __future__ import annotations

from typing import List

from fare_calculator import calculate_estimated_time, calculate_fare
from models import Query, Route, RouteSegment, SubwayNetwork, Transfer
from pathfinding import PathfindingConfig, PathNotFoundError, ShortestPath


class RouteService:
    """Plans routes on a SubwayNetwork and derives all route details."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def plan(self, query: Query) -> Route:
        """Compute the route, transfers, distance, time and fare for a query.

        Raises:
            ValueError: If stations are unknown or identical.
            PathNotFoundError: If no route satisfies the constraints.
        """
        start_name = self.network.resolve_name(query.start_station)
        if start_name is None:
            raise ValueError(
                f"Starting station '{query.start_station}' does not exist, please check the station name"
            )
        end_name = self.network.resolve_name(query.end_station)
        if end_name is None:
            raise ValueError(
                f"Ending station '{query.end_station}' does not exist, please check the station name"
            )
        if start_name == end_name:
            raise ValueError("Starting station cannot be the same as the ending station")

        preferred = [query.line_preference] if query.line_preference else []
        config = PathfindingConfig(
            mode=query.mode,
            max_transfers=query.max_transfers,
            preferred_lines=preferred,
        )
        source = self.network.get_number(start_name)
        target = self.network.get_number(end_name)
        search = ShortestPath(self.network.graph, source, config)
        if not search.has_path(target):
            limit_text = ""
            if query.max_transfers is not None:
                limit_text = f" within {query.max_transfers} transfer(s)"
            raise PathNotFoundError(f"No route found between '{start_name}' and '{end_name}'{limit_text}")

        numbers, edges = search.path_with_edges(target)
        names = [self.network.station_name(n) for n in numbers]
        total_distance = float(sum((edge.weight for edge in edges), 0.0))
        transfer_count = search.get_transfer_count(target)

        fare = calculate_fare(total_distance)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)

        return Route(
            station_sequence=names,
            total_distance_meters=total_distance,
            transfer_count=transfer_count,
            estimated_time_minutes=estimated_time,
            fare_yuan=fare.amount_yuan,
            segments=self._build_segments(names, edges),
            transfers=self._build_transfers(names, edges),
            lines=self._unique_lines(edges),
        )

    @staticmethod
    def _build_segments(names: List[str], edges: list) -> List[RouteSegment]:
        """Group consecutive edges on the same line into route segments."""
        segments: List[RouteSegment] = []
        if not edges:
            return segments
        seg_start = 0
        current_line = edges[0].line
        distance = 0.0
        for index, edge in enumerate(edges):
            if edge.line != current_line:
                segments.append(RouteSegment(names[seg_start], names[index], distance, current_line))
                seg_start = index
                current_line = edge.line
                distance = 0.0
            distance += edge.weight
        segments.append(RouteSegment(names[seg_start], names[-1], distance, current_line))
        return segments

    @staticmethod
    def _build_transfers(names: List[str], edges: list) -> List[Transfer]:
        """Identify the interchange stations where the line changes."""
        transfers: List[Transfer] = []
        for index in range(1, len(edges)):
            previous, current = edges[index - 1], edges[index]
            if previous.line != current.line:
                transfers.append(Transfer(names[index], previous.line, current.line))
        return transfers

    @staticmethod
    def _unique_lines(edges: list) -> List[str]:
        """Return the line names used by the route, in order of first use."""
        lines: List[str] = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)
        return lines
