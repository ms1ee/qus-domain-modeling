"""Route planning: combines the network, shortest-path search, and fare calculation."""

from errors import FareCalculationError, NoRouteError, SameStationError, UnknownStationError
from fare_calculator import Sum_money, calculate_estimated_time
from models import Route, Segment, Transfer
from pathfinding import PathfindingConfig, ShortestPath


def parse_line_preference(value):
    """Turn a --line_preference value (e.g. 'Line 1' or 'Line 1, Line 2') into a list."""
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def build_segments(names, edges):
    """Group consecutive edges served by the same line into segments."""
    segments = []
    if not edges:
        return segments
    segment_start = 0
    distance = 0.0
    for index, edge in enumerate(edges):
        if index > 0 and edge.line != edges[index - 1].line:
            segments.append(
                Segment(
                    line=edges[index - 1].line,
                    start=names[segment_start],
                    end=names[index],
                    distance_m=distance,
                    stop_count=index - segment_start,
                )
            )
            segment_start = index
            distance = 0.0
        distance += edge.weight
    segments.append(
        Segment(
            line=edges[-1].line,
            start=names[segment_start],
            end=names[len(edges)],
            distance_m=distance,
            stop_count=len(edges) - segment_start,
        )
    )
    return segments


def build_transfers(segments):
    """Describe each line change: the station where it happens and the lines involved."""
    transfers = []
    for index in range(len(segments) - 1):
        transfers.append(
            Transfer(
                station=segments[index].end,
                from_line=segments[index].line,
                to_line=segments[index + 1].line,
            )
        )
    return transfers


class RoutePlanner:
    """Plans a route between two stations and attaches distance, fare, and time."""

    def __init__(self, network):
        self.network = network

    def plan(self, start, end, mode="shortest_distance", max_transfers=None, line_preference=None):
        """Compute the route from start to end.

        start/end may be raw user input; they are standardized to official names.
        Raises UnknownStationError, SameStationError, NoRouteError,
        FareCalculationError, or ValueError for invalid configuration.
        """
        start_name = self.network.standardize(start)
        if start_name is None:
            raise UnknownStationError("Starting", start)
        end_name = self.network.standardize(end)
        if end_name is None:
            raise UnknownStationError("Ending", end)
        if start_name == end_name:
            raise SameStationError()

        preferred = parse_line_preference(line_preference)
        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)

        source_no = self.network.number_of(start_name)
        target_no = self.network.number_of(end_name)
        shortest = ShortestPath(self.network.graph, source_no, config)
        if not shortest.has_path_to(target_no):
            if max_transfers is not None:
                raise NoRouteError(
                    f"No route found from '{start_name}' to '{end_name}' "
                    f"within {max_transfers} transfer(s)"
                )
            raise NoRouteError(f"No route found from '{start_name}' to '{end_name}'")

        node_numbers, edges = shortest.path_with_edges(target_no)
        names = [self.network.name_of(number) for number in node_numbers]
        total_distance = sum(edge.weight for edge in edges)
        transfer_count = shortest.get_transfer_count(target_no)

        segments = build_segments(names, edges)
        transfers = build_transfers(segments)

        try:
            fare = Sum_money(total_distance)
        except ValueError as exc:
            raise FareCalculationError(f"Unable to calculate fare: {exc}") from exc
        estimated_time = calculate_estimated_time(total_distance, transfer_count)

        return Route(
            start=start_name,
            end=end_name,
            mode=mode,
            stations=names,
            segments=segments,
            transfers=transfers,
            total_distance_m=total_distance,
            transfer_count=transfer_count,
            fare_yuan=fare,
            estimated_time_min=estimated_time,
        )
