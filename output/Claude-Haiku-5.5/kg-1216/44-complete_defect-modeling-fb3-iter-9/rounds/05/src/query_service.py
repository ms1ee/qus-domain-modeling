"""Query orchestration: input parsing, validation, path calculation and fare computation."""

from errors import (
    InvalidQueryError,
    PathNotFoundError,
    SubwayError,
    UnknownLineError,
    UnknownStationError,
)
from fare_calculator import FareCalculator, calculate_estimated_time
from models import Path, Query, Transfer
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
INPUT_SEPARATOR = ";"


def parse_station_pair(text):
    """Split a 'Starting Station; Ending Station' string into two stripped names.

    Raises:
        InvalidQueryError: if the input does not contain exactly two non-empty parts.
    """
    if text is None:
        raise InvalidQueryError(INPUT_FORMAT_HINT)
    parts = text.split(INPUT_SEPARATOR)
    if len(parts) != 2:
        raise InvalidQueryError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InvalidQueryError(INPUT_FORMAT_HINT)
    return start, end


class QueryService:
    """Validates queries and computes paths, transfers, fares and time estimates."""

    def __init__(self, network, fare_calculator=None):
        self.network = network
        self.fare_calculator = fare_calculator or FareCalculator()

    def _unknown_station_message(self, role, name, suggestions):
        """Build the user-facing message for a nonexistent station."""
        message = f"{role} station '{name}' does not exist, please check the station name"
        if suggestions:
            message += f". Did you mean: {', '.join(suggestions)}?"
        return message

    def validate_options(self, mode, max_transfers, line_preference):
        """Validate query options and return the canonical preferred line name (or None).

        Raises:
            InvalidQueryError: on an unsupported mode, a negative transfer limit
                or an unknown line.
        """
        if mode not in VALID_MODES:
            raise InvalidQueryError(
                f"unsupported mode '{mode}', choose one of: {', '.join(VALID_MODES)}"
            )
        if max_transfers is not None:
            if isinstance(max_transfers, bool) or not isinstance(max_transfers, int) or max_transfers < 0:
                raise InvalidQueryError("max_transfers must be a non-negative integer")
        if line_preference is None or not str(line_preference).strip():
            return None
        try:
            return self.network.resolve_line_name(line_preference)
        except UnknownLineError as exc:
            message = f"Line '{line_preference}' does not exist, please check the line name"
            if exc.suggestions:
                message += f". Did you mean: {', '.join(exc.suggestions)}?"
            raise InvalidQueryError(message) from exc

    def resolve_query(self, query):
        """Return a copy of ``query`` with official station and line names.

        Raises:
            InvalidQueryError: for unknown stations, identical endpoints or invalid options.
        """
        try:
            start = self.network.standardize_station_name(query.start_station)
        except UnknownStationError as exc:
            raise InvalidQueryError(
                self._unknown_station_message("Starting", exc.name, exc.suggestions)
            ) from exc
        try:
            end = self.network.standardize_station_name(query.end_station)
        except UnknownStationError as exc:
            raise InvalidQueryError(
                self._unknown_station_message("Ending", exc.name, exc.suggestions)
            ) from exc
        if start == end:
            raise InvalidQueryError("Starting station cannot be the same as the ending station")
        preference = self.validate_options(query.mode, query.max_transfers, query.line_preference)
        return Query(
            start_station=start,
            end_station=end,
            mode=query.mode,
            max_transfers=query.max_transfers,
            line_preference=preference,
        )

    def run_query(self, query):
        """Compute the optimal path and its derived data for ``query``.

        Returns:
            A Path with station sequence, distance, transfers, lines, fare and time.

        Raises:
            InvalidQueryError: if the query is invalid.
            PathNotFoundError: if no route satisfies the constraints.
            FareCalculationError: if the fare cannot be computed.
        """
        resolved = self.resolve_query(query)
        preferred = [resolved.line_preference] if resolved.line_preference else []
        try:
            config = PathfindingConfig(resolved.mode, resolved.max_transfers, preferred)
        except ValueError as exc:
            raise InvalidQueryError(str(exc)) from exc

        source = self.network.get_station_number(resolved.start_station)
        target = self.network.get_station_number(resolved.end_station)
        try:
            search = ShortestPath(self.network.graph, source, config)
            node_numbers, edges = search.path_with_edges(target)
            transfer_count = search.get_transfer_count(target)
        except PathNotFoundError as exc:
            raise PathNotFoundError(
                f"no route found from '{resolved.start_station}' to '{resolved.end_station}'"
                + (
                    f" with at most {resolved.max_transfers} transfer(s)"
                    if resolved.max_transfers is not None
                    else ""
                )
            ) from exc

        names = [self.network.get_station_name(number) for number in node_numbers]
        transfers = []
        for index in range(1, len(edges)):
            if edges[index].line != edges[index - 1].line:
                transfers.append(
                    Transfer(
                        station_name=names[index],
                        from_line=edges[index - 1].line,
                        to_line=edges[index].line,
                    )
                )

        total_distance = sum(edge.weight for edge in edges)
        fare = self.fare_calculator.calculate(total_distance)
        lines = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        return Path(
            station_sequence=names,
            total_distance_meters=total_distance,
            transfer_count=transfer_count,
            estimated_time_minutes=calculate_estimated_time(total_distance, transfer_count),
            fare_yuan=fare,
            edges=edges,
            transfers=transfers,
            lines=lines,
        )


__all__ = ["QueryService", "parse_station_pair", "INPUT_FORMAT_HINT", "SubwayError"]
